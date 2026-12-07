"""
The channel caps the profile (`ADR-0038` § 7): an administrator administers from the local network, and is an advanced
person on the public address. The channel is the port the request reached, asked at every request.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.authentication import _PROFILE_LABELS, SESSION_COOKIE
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

PUBLIC_PORT = 8183
LAN_PORT = 8186
LISTENERS = Listeners(public_port=PUBLIC_PORT, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))

BANNER = '<section class="health-cartouche">banner</section>'


def app_in(tmp_path: Path) -> FastAPI:
    (tmp_path / "console.html").write_text("<p>full console</p>", encoding="utf-8")
    (tmp_path / "console-banner.html").write_text(BANNER, encoding="utf-8")
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")

    return create_app(tmp_path, LISTENERS, LANGUAGES, paths)


def at(app: FastAPI, port: int) -> TestClient:
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_an_administrator_on_the_local_network_has_the_full_console_and_the_access_page(tmp_path: Path):
    web = signed_in(at(app_in(tmp_path), LAN_PORT))

    full = web.get("/console.html")

    assert full.status_code == 200 and "full console" in full.text
    assert web.get("/access/").status_code == 200


def test_the_access_page_says_who_is_who_and_where(tmp_path: Path):
    page = signed_in(at(app_in(tmp_path), LAN_PORT)).get("/access/?lang=en").text

    assert "Who is who" in page and "local network, Tailscale or WireGuard" in page
    assert "never gives more rights" in page


@pytest.mark.parametrize("path", ["/", "/console.html"])
def test_an_administrator_on_the_public_address_is_led_where_an_advanced_person_goes(tmp_path: Path, path: str):
    reply = signed_in(at(app_in(tmp_path), PUBLIC_PORT)).get(path)

    assert reply.status_code == 302 and reply.headers["location"] == "/simple"


def test_the_access_page_is_refused_to_an_administrator_on_the_public_address_and_says_where_to_go(tmp_path: Path):
    reply = signed_in(at(app_in(tmp_path), PUBLIC_PORT)).get("/access/?lang=en")

    assert reply.status_code == 403
    assert "local network" in reply.text and "public address" in reply.text


def test_an_administrator_on_the_public_address_changes_nothing(tmp_path: Path):
    web = signed_in(at(app_in(tmp_path), PUBLIC_PORT))

    save = web.post("/access/save", data={"box__service:jellyfin__user": "on"})
    close = web.post("/settings/sessions/close?lang=en", data={"session": "anyone"})

    assert save.status_code == 403 and not (tmp_path / "access_owner.yml").exists()
    assert close.status_code == 403 and "local network" in close.text


def test_the_channel_is_judged_at_every_request_not_when_signing_in(tmp_path: Path):
    app = app_in(tmp_path)
    inside = signed_in(at(app, LAN_PORT))
    outside = at(app, PUBLIC_PORT)
    outside.cookies.set(SESSION_COOKIE, inside.cookies.get(SESSION_COOKIE))

    assert inside.get("/console.html").status_code == 200

    replayed = outside.get("/console.html")

    assert replayed.status_code == 302 and replayed.headers["location"] == "/simple"


@pytest.mark.parametrize("port", [PUBLIC_PORT, LAN_PORT])
@pytest.mark.parametrize("sign", [as_user, as_advanced])
def test_the_channel_changes_nothing_for_the_others(tmp_path: Path, port: int, sign):
    reply = sign(at(app_in(tmp_path), port)).get("/console.html")

    assert reply.status_code == 302 and reply.headers["location"] == "/simple"


def test_every_profile_has_a_label_in_my_profile():
    assert set(_PROFILE_LABELS) == {"admin", "advanced", "user"}
