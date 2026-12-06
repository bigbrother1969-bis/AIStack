"""
The page "Accès par profil" (`ADR-0038`, B3): administrators only, the grid, the governed write and its record.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))

TARGETS = (
    "targets:\n"
    '  - name: Jellyfin\n    url: https://jellyfin.example.org\n    category: "Divertissement & Bureau"\n'
    "  - name: Pi-hole\n    url: https://pihole.example.org\n"
)


def app_in(tmp_path: Path):
    cmdb = tmp_path / "cmdb_probe_targets.yml"
    cmdb.write_text(TARGETS, encoding="utf-8")
    paths = WebPaths(cmdb_probe_targets=cmdb, access_owner=tmp_path / "access_owner.yml")

    return create_app(tmp_path, LISTENERS, LANGUAGES, paths)


def client(app, port: int = 8186) -> TestClient:
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def ticked(page: str) -> dict[str, str]:
    """The form the page shows: every box that is ticked and can be sent."""

    return {name: "on" for name in re.findall(r'name="(box__[^"]+)"[^>]*\bchecked', page)}


def test_the_page_lists_the_screens_and_the_services_with_their_boxes(tmp_path: Path):
    page = signed_in(client(app_in(tmp_path))).get("/access/?lang=en").text

    assert "Access by profile" in page
    assert "box__security__advanced" in ticked(page)
    assert "box__security__user" not in page  # the code does not let Security be shown to a user: greyed, unnamed
    assert "Jellyfin" in page and "Divertissement &amp; Bureau" in page and "Pi-hole" in page
    assert "box__service:jellyfin__user" in page and "box__service:jellyfin__user" not in ticked(page)
    assert "only hides its card" in page


def test_the_page_is_for_administrators_alone(tmp_path: Path):
    app = app_in(tmp_path)

    assert client(app).get("/access/").status_code == 303
    assert as_user(client(app)).get("/access/").status_code == 403
    assert as_advanced(client(app)).get("/access/").status_code == 403
    assert signed_in(client(app)).get("/access/").status_code == 200


def test_a_user_cannot_save(tmp_path: Path):
    app = app_in(tmp_path)
    reply = as_user(client(app)).post("/access/save", data={"box__service:jellyfin__user": "on"})

    assert reply.status_code == 403
    assert not (tmp_path / "access_owner.yml").exists()


def test_saving_writes_the_choice_and_the_page_shows_it(tmp_path: Path):
    app = app_in(tmp_path)
    web = signed_in(client(app))
    form = ticked(web.get("/access/?lang=en").text) | {"box__service:jellyfin__user": "on"}

    reply = web.post("/access/save", data=form)

    assert reply.status_code == 303 and reply.headers["location"].startswith("/access/?status=")
    written = (tmp_path / "access_owner.yml").read_text(encoding="utf-8")
    assert "service:jellyfin: [user]" in written and "security" not in written
    assert "box__service:jellyfin__user" in ticked(web.get("/access/?lang=en").text)


def test_the_owner_file_changes_who_reaches_the_service_at_once(tmp_path: Path):
    app = app_in(tmp_path)
    web = signed_in(client(app))
    web.post("/access/save", data=ticked(web.get("/access/").text) | {"box__service:jellyfin__user": "on"})

    from aistack.web.access import access_table

    request = type("R", (), {"app": app})()
    table = access_table(request)  # type: ignore[arg-type]

    assert table.allows("service:jellyfin", "user") and not table.allows("service:jellyfin", "anonymous")


def test_a_box_sent_past_the_limit_of_the_code_is_not_kept(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path)))
    form = ticked(web.get("/access/").text) | {"box__security__user": "on", "box__security__anonymous": "on"}

    web.post("/access/save", data=form)

    assert not (tmp_path / "access_owner.yml").exists()


def test_a_second_save_keeps_a_copy_and_the_change_is_recorded(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path)), name="Fabrice")
    base = ticked(web.get("/access/").text)

    web.post("/access/save", data=base | {"box__service:jellyfin__user": "on"})
    web.post("/access/save", data=base | {"box__service:jellyfin__user": "on", "box__service:pi-hole__advanced": "on"})

    assert len(list(tmp_path.glob("access_owner.yml.avant-acces-*"))) == 1
    record = json.loads((tmp_path / "declaration-change.json").read_text(encoding="utf-8"))
    assert record["author"] == "Fabrice"
    assert record["reason"] == "access screen: service:pi-hole +advanced"


def test_closing_what_ships_open_is_kept_and_a_form_that_changes_nothing_writes_nothing(tmp_path: Path):
    web = signed_in(client(app_in(tmp_path)))
    base = ticked(web.get("/access/").text)

    web.post("/access/save", data=base)
    assert not (tmp_path / "access_owner.yml").exists()

    closed = {key: value for key, value in base.items() if key != "box__help__anonymous"}
    web.post("/access/save", data=closed)

    assert "help: [user, advanced]" in (tmp_path / "access_owner.yml").read_text(encoding="utf-8")


def test_settings_leads_administrators_to_the_page(tmp_path: Path):
    page = signed_in(client(app_in(tmp_path))).get("/settings?lang=en").text

    assert 'href="/access/"' in page
