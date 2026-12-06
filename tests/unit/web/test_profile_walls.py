"""
What each profile does not get (`ADR-0038`, B7): the walls between the four profiles, on the pages that matter.

Not signed in, nothing about the machine; signed in as a user or an advanced person, never the full console.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

LAN_PORT = 8186
LISTENERS = Listeners(public_port=8183, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))

BANNER = '<section class="health-cartouche">banner</section>'


@pytest.fixture(autouse=True)
def no_machine(monkeypatch):
    monkeypatch.setattr("aistack.web.simple_console._gauges", lambda request: ())
    monkeypatch.setattr("aistack.web.simple_console.all_entries", lambda *args, **kwargs: [])


def client(tmp_path: Path, port: int = LAN_PORT) -> TestClient:
    (tmp_path / "console.html").write_text("<p>full console</p>", encoding="utf-8")
    (tmp_path / "console-banner.html").write_text(BANNER, encoding="utf-8")
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")

    return TestClient(create_app(tmp_path, LISTENERS, LANGUAGES, paths), base_url=f"http://testserver:{port}", follow_redirects=False)


def test_the_homepage_tells_a_visitor_nothing_about_the_machine(tmp_path: Path):
    page = client(tmp_path).get("/home?lang=en").text

    for state in ('class="disk-gauges', 'class="health-cartouche"', 'class="gauge', "data-pending", "full console"):
        assert state not in page


@pytest.mark.parametrize("path", ["/simple", "/simple/", "/access/"])
def test_a_visitor_who_is_not_signed_in_opens_no_console_and_no_settings_of_access(tmp_path: Path, path: str):
    reply = client(tmp_path).get(path)

    assert reply.status_code in (303, 403)
    assert b"disk-gauges" not in reply.content and b"health-cartouche" not in reply.content


@pytest.mark.parametrize("sign", [as_user, as_advanced])
def test_neither_a_user_nor_an_advanced_person_opens_the_full_console_or_the_access_page(tmp_path: Path, sign):
    web = sign(client(tmp_path))

    full = web.get("/console.html")
    access = web.get("/access/")

    assert full.status_code == 302 and full.headers["location"] == "/simple"
    assert b"full console" not in full.content
    assert access.status_code != 200


def test_only_the_administrator_gets_the_full_console(tmp_path: Path):
    reply = signed_in(client(tmp_path)).get("/console.html")

    assert reply.status_code == 200 and "full console" in reply.text


def test_the_health_banner_is_the_advanced_persons_alone(tmp_path: Path):
    assert 'class="health-cartouche"' in as_advanced(client(tmp_path)).get("/simple/").text
    assert 'class="health-cartouche"' not in as_user(client(tmp_path)).get("/simple/").text
    assert 'class="health-cartouche"' not in client(tmp_path).get("/home").text
