"""
The text of the left column on the homepages (`ADR-0038`, B7b): it says what the page shows, not what the console does.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_user

LAN_PORT = 8186
LISTENERS = Listeners(public_port=8183, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))


@pytest.fixture(autouse=True)
def no_machine(monkeypatch):
    monkeypatch.setattr("aistack.web.simple_console._gauges", lambda request: ())
    monkeypatch.setattr("aistack.web.simple_console.all_entries", lambda *args, **kwargs: [])


def client(tmp_path: Path) -> TestClient:
    paths = WebPaths(cmdb_probe_targets=tmp_path / "cmdb.yml", access_owner=tmp_path / "access_owner.yml")

    return TestClient(create_app(tmp_path, LISTENERS, LANGUAGES, paths), base_url=f"http://testserver:{LAN_PORT}", follow_redirects=False)


@pytest.mark.parametrize(("lang", "says", "not_says"), [
    ("fr", "Ici, les écrans d'AIStack", "En haut, l'état de santé"),
    ("en", "Here are the AIStack screens", "At the top"),
])
def test_the_homepage_does_not_describe_the_console(tmp_path: Path, lang: str, says: str, not_says: str):
    page = client(tmp_path).get(f"/home?lang={lang}").text

    assert says in page.replace("&#39;", "'")
    assert not_says not in page


def test_the_light_console_keeps_the_text_of_the_console(tmp_path: Path):
    page = as_user(client(tmp_path)).get("/simple/?lang=fr").text

    assert "En haut, l'état de santé" in page.replace("&#39;", "'")
    assert "Ici, les écrans d'AIStack" not in page.replace("&#39;", "'")
