"""
The advanced console (`ADR-0038`, B5): the simplified console, with the read-and-diagnose cards under the gauges for an
advanced person alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

PUBLIC_PORT = 8183
LAN_PORT = 8186
LISTENERS = Listeners(public_port=PUBLIC_PORT, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))


@pytest.fixture(autouse=True)
def no_machine(monkeypatch):
    """The gauges and the findings read the machine: this test is about the cards, not about them."""

    monkeypatch.setattr("aistack.web.simple_console._gauges", lambda request: ())
    monkeypatch.setattr("aistack.web.simple_console.all_entries", lambda *args, **kwargs: [])


def client(tmp_path: Path, port: int = LAN_PORT) -> TestClient:
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")
    app = create_app(tmp_path, LISTENERS, LANGUAGES, paths)

    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_an_advanced_person_gets_the_diagnostic_cards_under_the_gauges(tmp_path: Path):
    page = as_advanced(client(tmp_path)).get("/simple/?lang=en").text

    assert "Read and diagnose" in page
    assert 'href="/security/"' in page and 'href="/troubleshooting/"' in page and 'href="/timemachine/"' in page


def test_a_user_gets_the_light_console_without_them(tmp_path: Path):
    page = as_user(client(tmp_path)).get("/simple/?lang=en").text

    assert "Read and diagnose" not in page and 'href="/security/"' not in page


def test_an_administrator_keeps_the_console_as_it_was(tmp_path: Path):
    page = signed_in(client(tmp_path)).get("/simple/?lang=en").text

    assert "Read and diagnose" not in page and 'href="/console.html"' in page


def test_the_screens_of_the_local_network_are_not_offered_from_the_public_address(tmp_path: Path):
    page = as_advanced(client(tmp_path, PUBLIC_PORT)).get("/simple/?lang=en").text

    assert 'href="/security/"' not in page


def test_what_the_owner_closes_to_advanced_leaves_the_cards(tmp_path: Path):
    from aistack.access import render_overrides

    (tmp_path / "access_owner.yml").write_text(render_overrides({"security": frozenset()}), encoding="utf-8")
    page = as_advanced(client(tmp_path)).get("/simple/?lang=en").text

    assert 'href="/security/"' not in page and 'href="/troubleshooting/"' in page
