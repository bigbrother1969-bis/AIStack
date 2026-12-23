"""The page "Exposition des services" (`ADR-0038` § 7, X3): administrators only, read only, judged on the snapshot."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(
    reference="fr", available=(Language("fr", "Français"), Language("en", "English"))
)

TARGETS = (
    "targets:\n"
    "  - name: Jellyfin\n    url: https://jellyfin.example.org\n"
    "  - name: Gitea\n    url: https://gitea.example.org\n"
)


def snapshot_text(stamp: datetime) -> str:
    return (
        f"# aistack-collected-at: {stamp.isoformat(timespec='seconds')}\n"
        "rules: 3\n"
        "rule: app jellyfin.example.org -\n"
        "rule: status-403 gitea.example.org -\n"
        "rule: status-404 - -\n"
    )


def app_in(tmp_path: Path, *, snapshot: bool = True, wishes: str | None = None):
    cmdb = tmp_path / "cmdb_probe_targets.yml"
    cmdb.write_text(TARGETS, encoding="utf-8")
    owner = tmp_path / "exposure_owner.yml"

    if wishes is not None:
        owner.write_text(wishes, encoding="utf-8")

    if snapshot:
        folder = tmp_path / "security-host"
        folder.mkdir()
        (folder / "tunnel-ingress.txt").write_text(
            snapshot_text(datetime.now(timezone.utc)), encoding="utf-8"
        )

    paths = WebPaths(
        cmdb_probe_targets=cmdb,
        access_owner=tmp_path / "access_owner.yml",
        exposure_owner=owner,
    )

    return create_app(tmp_path, LISTENERS, LANGUAGES, paths)


def client(app, port: int = 8186) -> TestClient:
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_the_page_is_for_administrators_alone(tmp_path: Path):
    app = app_in(tmp_path)

    assert client(app).get("/access/exposure").status_code == 303
    assert as_user(client(app)).get("/access/exposure").status_code == 403
    assert as_advanced(client(app)).get("/access/exposure").status_code == 403
    assert signed_in(client(app)).get("/access/exposure").status_code == 200


def test_the_page_shows_what_the_snapshot_says_and_the_gap_with_the_wishes(
    tmp_path: Path,
):
    wishes = (
        "internet: [service:jellyfin, service:gitea]\nown_account: [service:jellyfin]\n"
    )
    page = (
        signed_in(client(app_in(tmp_path, wishes=wishes)))
        .get("/access/exposure?lang=en")
        .text
    )

    assert "Service exposure" in page
    assert "jellyfin.example.org" in page and "gitea.example.org" in page
    assert "no sign-in of its own: the ceiling refuses" in page


def test_without_a_snapshot_the_page_says_nothing_is_judged(tmp_path: Path):
    page = (
        signed_in(client(app_in(tmp_path, snapshot=False)))
        .get("/access/exposure?lang=en")
        .text
    )

    assert "nothing is judged" in page and "Not measured" in page


def test_unreadable_wishes_do_not_break_the_page(tmp_path: Path):
    page = (
        signed_in(client(app_in(tmp_path, wishes="internet: [oops]\n")))
        .get("/access/exposure?lang=en")
        .text
    )

    assert "cannot be read" in page


def test_the_access_page_links_to_it(tmp_path: Path):
    page = signed_in(client(app_in(tmp_path))).get("/access/?lang=en").text

    assert 'href="/access/exposure' in page
