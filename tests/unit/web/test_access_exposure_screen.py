"""The page "Exposition des services" (`ADR-0038` § 7, X3, X4): administrators only, judged on the snapshot, wishes saved, script."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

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


def snapshot_text(stamp: datetime, *, extra: bool = False) -> str:
    more = (
        ("rule: app accueil.example.org -\nrule: app *.example.net -\n")
        if extra
        else ""
    )

    return (
        f"# aistack-collected-at: {stamp.isoformat(timespec='seconds')}\n"
        f"rules: {5 if extra else 3}\n"
        "rule: app jellyfin.example.org -\n"
        "rule: status-403 gitea.example.org -\n"
        f"{more}"
        "rule: status-404 - -\n"
    )


def app_in(
    tmp_path: Path,
    *,
    snapshot: bool = True,
    wishes: str | None = None,
    extra: bool = False,
):
    tmp_path.mkdir(parents=True, exist_ok=True)
    cmdb = tmp_path / "cmdb_probe_targets.yml"
    cmdb.write_text(TARGETS, encoding="utf-8")
    owner = tmp_path / "exposure_owner.yml"

    if wishes is not None:
        owner.write_text(wishes, encoding="utf-8")

    if snapshot:
        folder = tmp_path / "security-host"
        folder.mkdir()
        (folder / "tunnel-ingress.txt").write_text(
            snapshot_text(datetime.now(timezone.utc), extra=extra), encoding="utf-8"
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
    assert "no protection: the ceiling refuses" in page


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


def test_the_page_is_a_form_with_a_class_and_a_box_per_service(tmp_path: Path):
    page = signed_in(client(app_in(tmp_path))).get("/access/exposure?lang=en").text

    assert (
        'name="class__service:jellyfin"' in page
        and 'name="internet__service:jellyfin"' in page
    )
    assert "Public by design" in page and 'action="/access/exposure/save"' in page


def test_saving_writes_the_wishes_and_the_page_shows_them(tmp_path: Path):
    app = app_in(tmp_path)
    web = signed_in(client(app), name="Fabrice")

    reply = web.post(
        "/access/exposure/save",
        data={
            "class__service:jellyfin": "own",
            "internet__service:jellyfin": "on",
            "class__service:gitea": "design",
        },
    )

    assert reply.status_code == 303 and reply.headers["location"].startswith(
        "/access/exposure?status="
    )
    written = (tmp_path / "exposure_owner.yml").read_text(encoding="utf-8")
    assert (
        "internet: ['service:jellyfin']" in written
        and "own_account: ['service:jellyfin']" in written
    )
    assert "public_by_design: ['service:gitea']" in written
    record = json.loads(
        (tmp_path / "declaration-change.json").read_text(encoding="utf-8")
    )
    assert record["author"] == "Fabrice" and record["reason"].startswith(
        "exposure screen: service:jellyfin class=own +internet; service:gitea class=design"
    )
    page = web.get("/access/exposure?lang=en").text
    assert re.search(r'name="internet__service:jellyfin"[^>]*checked', page)


def test_a_request_for_the_internet_without_protection_is_refused_and_said(
    tmp_path: Path,
):
    web = signed_in(client(app_in(tmp_path)))

    reply = web.post("/access/exposure/save", data={"internet__service:gitea": "on"})

    assert "refused" in unquote(
        reply.headers["location"]
    ).lower() or "refus" in unquote(reply.headers["location"])
    assert not (tmp_path / "exposure_owner.yml").exists()


def test_a_second_save_keeps_a_copy(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path)))

    web.post(
        "/access/exposure/save",
        data={"class__service:jellyfin": "own", "internet__service:jellyfin": "on"},
    )
    web.post("/access/exposure/save", data={"class__service:jellyfin": "own"})

    assert len(list(tmp_path.glob("exposure_owner.yml.avant-exposition-*"))) == 1


def test_a_user_cannot_save(tmp_path: Path):
    reply = as_user(client(app_in(tmp_path))).post(
        "/access/exposure/save", data={"class__service:jellyfin": "own"}
    )

    assert reply.status_code == 403
    assert not (tmp_path / "exposure_owner.yml").exists()


def test_unreadable_wishes_are_never_overwritten(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path, wishes="internet: [oops]\n")))

    reply = web.post("/access/exposure/save", data={"class__service:jellyfin": "own"})

    assert reply.status_code == 303
    assert (tmp_path / "exposure_owner.yml").read_text(
        encoding="utf-8"
    ) == "internet: [oops]\n"


def test_the_script_opens_what_is_wanted_and_closes_the_rest(tmp_path: Path):
    wishes = "internet: [service:jellyfin]\nown_account: [service:jellyfin]\n"
    reply = signed_in(client(app_in(tmp_path, wishes=wishes))).get(
        "/access/exposure/script"
    )

    assert reply.status_code == 200
    assert "exposition-appliquer.sh" in reply.headers["content-disposition"]
    assert (
        'PUBLIC="jellyfin.example.org"' in reply.text
        and 'PRIVATE="gitea.example.org"' in reply.text
    )


def test_no_script_without_a_recent_snapshot_and_none_for_a_user(tmp_path: Path):
    assert (
        signed_in(client(app_in(tmp_path, snapshot=False)))
        .get("/access/exposure/script")
        .status_code
        == 409
    )
    assert as_user(client(app_in(tmp_path / "again"))).get(
        "/access/exposure/script"
    ).status_code in (403, 404)


def test_names_outside_the_catalogue_are_rows_of_the_form_and_wildcards_are_listed_apart(
    tmp_path: Path,
):
    page = (
        signed_in(client(app_in(tmp_path, extra=True)))
        .get("/access/exposure?lang=en")
        .text
    )

    assert (
        'name="class__host:accueil.example.org"' in page
        and 'name="internet__host:accueil.example.org"' in page
    )
    assert "Unmanaged" in page and "*.example.net" in page
    assert 'name="class__host:*.example.net"' not in page


def test_a_name_outside_the_catalogue_can_be_classed_and_saved(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path, extra=True)))

    web.post(
        "/access/exposure/save",
        data={
            "class__host:accueil.example.org": "design",
            "internet__host:accueil.example.org": "on",
        },
    )

    written = (tmp_path / "exposure_owner.yml").read_text(encoding="utf-8")
    assert "public_by_design: ['host:accueil.example.org']" in written
    assert "internet: ['host:accueil.example.org']" in written


def test_the_script_leaves_an_unclassed_name_alone_and_closes_a_classed_one(
    tmp_path: Path,
):
    alone = (
        signed_in(client(app_in(tmp_path / "a", extra=True)))
        .get("/access/exposure/script")
        .text
    )
    wishes = "public_by_design: ['host:accueil.example.org']\n"
    closed = (
        signed_in(client(app_in(tmp_path / "b", extra=True, wishes=wishes)))
        .get("/access/exposure/script")
        .text
    )

    assert "accueil.example.org" not in alone
    private = re.search(r'PRIVATE="([^"]*)"', closed)

    assert private is not None and "accueil.example.org" in private.group(1).split()


def test_a_refusal_is_shown_in_the_warning_colour(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path)))

    reply = web.post("/access/exposure/save", data={"internet__service:gitea": "on"})
    page = web.get(reply.headers["location"] + "&lang=en").text

    assert "bad=1" in reply.headers["location"] and 'class="status bad"' in page
    saved = web.post("/access/exposure/save", data={"class__service:gitea": "own"})

    assert "bad=1" not in saved.headers["location"]
