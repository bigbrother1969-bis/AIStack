"""
The landing by profile (`ADR-0038`, B6): the root leads everyone to their own page, and the full console is the
administrators'.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from aistack.web.landing import landing_path
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

PUBLIC_PORT = 8183
LAN_PORT = 8186
LISTENERS = Listeners(public_port=PUBLIC_PORT, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))

NOBODY = None
EVERYONE = [
    (NOBODY, "/home"),
    (as_user, "/simple"),
    (as_advanced, "/simple"),
    (signed_in, "/console.html"),
]
NOT_ADMINS = EVERYONE[:3]


def client(tmp_path: Path, port: int = LAN_PORT) -> TestClient:
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")
    app = create_app(tmp_path, LISTENERS, LANGUAGES, paths)

    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def as_profile(web: TestClient, sign):
    return web if sign is NOBODY else sign(web)


def test_each_profile_has_its_page():
    assert landing_path(None) == "/home"
    assert landing_path("user") == "/simple"
    assert landing_path("advanced") == "/simple"
    assert landing_path("admin") == "/console.html"


@pytest.mark.parametrize("port", [PUBLIC_PORT, LAN_PORT])
@pytest.mark.parametrize("path", ["/", "/index.html"])
@pytest.mark.parametrize(("sign", "landing"), EVERYONE)
def test_the_root_leads_each_profile_to_its_page(tmp_path: Path, port: int, path: str, sign, landing: str):
    # On the public address an administrator has the advanced profile (ADR-0038 § 7): the simplified console.
    if sign is signed_in and port == PUBLIC_PORT:
        landing = "/simple"

    reply = as_profile(client(tmp_path, port), sign).get(path)

    assert reply.status_code == 302
    assert reply.headers["location"] == landing


@pytest.mark.parametrize(("sign", "landing"), EVERYONE)
def test_the_chosen_language_follows_the_redirect(tmp_path: Path, sign, landing: str):
    reply = as_profile(client(tmp_path), sign).get("/?lang=en")

    assert reply.headers["location"] == f"{landing}?lang=en"


def test_an_administrator_opens_the_full_console(tmp_path: Path):
    (tmp_path / "console.html").write_text("<p>console</p>", encoding="utf-8")

    reply = signed_in(client(tmp_path)).get("/console.html")

    assert reply.status_code == 200 and "<p>console</p>" in reply.text


@pytest.mark.parametrize("port", [PUBLIC_PORT, LAN_PORT])
@pytest.mark.parametrize(("sign", "landing"), NOT_ADMINS)
def test_nobody_else_opens_the_full_console_and_each_goes_to_their_page(tmp_path: Path, port: int, sign, landing: str):
    (tmp_path / "console.html").write_text("<p>console</p>", encoding="utf-8")
    web = as_profile(client(tmp_path, port), sign)

    for path in ("/console.html", "/console.html?lang=en"):
        reply = web.get(path)

        assert reply.status_code == 302
        assert reply.headers["location"] == landing + ("?lang=en" if "lang" in path else "")
        assert b"console" not in reply.content


def test_the_head_of_the_full_console_is_refused_the_same_way(tmp_path: Path):
    reply = as_user(client(tmp_path)).head("/console.html")

    assert reply.status_code == 302 and reply.headers["location"] == "/simple"


def test_the_other_console_pages_are_not_touched(tmp_path: Path):
    web = client(tmp_path)

    for path in ("/help", "/legal", "/license", "/settings"):
        assert web.get(path).status_code == 200
