"""
The consoles' common frame (`ADR-0038`, B5b): the same left column everywhere, the disks on every console, and the health
banner on the advanced one alone.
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


@pytest.fixture(autouse=True)
def no_machine(monkeypatch):
    """The gauges and the findings read the machine: these tests are about the frame, not about them."""

    monkeypatch.setattr("aistack.web.simple_console._gauges", lambda request: ())
    monkeypatch.setattr("aistack.web.simple_console.all_entries", lambda *args, **kwargs: [])


def client(tmp_path: Path, port: int = LAN_PORT) -> TestClient:
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")
    app = create_app(tmp_path, LISTENERS, LANGUAGES, paths)

    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_the_light_console_carries_the_left_column(tmp_path: Path):
    page = as_user(client(tmp_path)).get("/simple/?lang=en").text

    assert 'class="console-aside"' in page and 'class="lockup"' in page
    for path in ("/help", "/legal", "/license", "/ghe"):
        assert f'href="{path}"' in page
    assert 'class="settings-link"' in page


def test_the_homepages_carry_the_same_column_but_show_no_disk(tmp_path: Path):
    page = client(tmp_path).get("/home?lang=en").text

    assert 'class="console-aside"' in page and 'href="/ghe"' in page and 'href="/home"' in page
    assert 'class="disk-gauges' not in page


@pytest.mark.parametrize("sign", [as_user, as_advanced, signed_in])
def test_every_console_shows_the_occupation_of_the_disks(tmp_path: Path, sign):
    page = sign(client(tmp_path)).get("/simple/?lang=en").text

    assert 'class="disk-gauges' in page


def test_only_an_advanced_person_gets_the_health_banner(tmp_path: Path):
    (tmp_path / "console-banner.html").write_text('<section class="health-cartouche">FR</section>', encoding="utf-8")
    (tmp_path / "console-banner.en.html").write_text('<section class="health-cartouche">EN</section>', encoding="utf-8")

    assert "EN</section>" in as_advanced(client(tmp_path)).get("/simple/?lang=en").text
    assert "FR</section>" in as_advanced(client(tmp_path)).get("/simple/?lang=fr").text
    assert "EN</section>" not in as_user(client(tmp_path)).get("/simple/?lang=en").text
    assert "EN</section>" not in signed_in(client(tmp_path)).get("/simple/?lang=en").text


def test_before_the_first_generation_the_advanced_console_still_opens(tmp_path: Path):
    reply = as_advanced(client(tmp_path)).get("/simple/?lang=en")

    assert reply.status_code == 200 and 'class="health-cartouche"' not in reply.text


def test_a_language_chosen_on_the_console_is_remembered(tmp_path: Path):
    reply = as_user(client(tmp_path)).get("/simple/?lang=en")

    assert "set-cookie" in reply.headers
