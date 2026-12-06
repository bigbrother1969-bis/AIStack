"""
The homepages (`ADR-0038`, B4): `/home`, one page with three contents, made from the table, never a state.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from aistack.access import ANONYMOUS, USER, render_overrides
from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners, serve_on_lan_only
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

PUBLIC_PORT = 8183
LAN_PORT = 8186
LISTENERS = Listeners(public_port=PUBLIC_PORT, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))

TARGETS = (
    "targets:\n"
    '  - name: Jellyfin\n    url: https://jellyfin.example.org\n    category: "Divertissement & Bureau"\n'
    "  - name: Pi-hole\n    url: https://pihole.example.org\n"
)


def app_in(tmp_path: Path, choices=None):
    cmdb = tmp_path / "cmdb_probe_targets.yml"
    cmdb.write_text(TARGETS, encoding="utf-8")
    owner = tmp_path / "access_owner.yml"

    if choices:
        owner.write_text(render_overrides(choices), encoding="utf-8")

    return create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths(cmdb_probe_targets=cmdb, access_owner=owner))


def client(app, port: int) -> TestClient:
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_the_screens_read_by_the_local_network_are_the_ones_the_page_leaves_out_elsewhere(tmp_path: Path):
    """The page leans on how the application declares its routers: Security is one of those served on the LAN only."""

    app = app_in(tmp_path)
    lan_only = {prefix for prefix, _router, guard in app.state.routers if prefix and guard is serve_on_lan_only}

    assert "/security" in lan_only


def test_an_anonymous_person_sees_the_cards_the_table_opens_and_the_way_to_sign_in(tmp_path: Path):
    app = app_in(tmp_path, {"service:jellyfin": frozenset({ANONYMOUS})})
    reply = client(app, PUBLIC_PORT).get("/home?lang=en")

    assert reply.status_code == 200
    assert "Welcome to the digital home" in reply.text
    assert 'href="/help"' in reply.text
    assert 'href="https://jellyfin.example.org"' in reply.text
    assert "pihole.example.org" not in reply.text
    assert 'href="/login?next=%2Fhome"' in reply.text


def test_an_anonymous_person_sees_nothing_of_the_machines(tmp_path: Path):
    page = client(app_in(tmp_path), PUBLIC_PORT).get("/home?lang=en").text

    for forbidden in ("/security", "/simple", "/troubleshooting", "/boot-check", "/health.html", "/architecture.html"):
        assert forbidden not in page

    assert 'class="gauge' not in page and 'class="badge' not in page and "data-pending" not in page


def test_a_user_gets_the_light_homepage_with_the_screens_the_table_opens_to_them(tmp_path: Path):
    page = as_user(client(app_in(tmp_path), LAN_PORT)).get("/home?lang=en").text

    assert "Welcome to the digital home" in page
    assert 'href="/simple/"' in page and 'href="/ask/"' in page
    assert "/security/" not in page
    assert "/login?next" not in page  # already signed in


def test_an_advanced_person_gets_the_diagnostic_homepage(tmp_path: Path):
    page = as_advanced(client(app_in(tmp_path), LAN_PORT)).get("/home?lang=en").text

    assert "Home — read and diagnose" in page
    assert 'href="/security/"' in page and 'href="/timemachine/"' in page
    assert 'href="/access/"' not in page and 'href="/console.html"' not in page


def test_a_screen_of_the_local_network_is_not_offered_from_the_public_address(tmp_path: Path):
    web = as_advanced(client(app_in(tmp_path), PUBLIC_PORT))
    page = web.get("/home?lang=en").text

    assert 'href="/security/"' not in page
    assert "only open from the home network" in page
    assert 'href="/help"' in page


def test_an_administrator_gets_everything_including_what_is_not_classified(tmp_path: Path):
    page = signed_in(client(app_in(tmp_path), LAN_PORT)).get("/home?lang=en").text

    assert "Home — administration" in page
    assert 'href="/access/"' in page and 'href="/console.html"' in page and 'href="/security/"' in page
    assert "Jellyfin" in page and "Pi-hole" in page and "Unclassified" in page


def test_a_service_ticked_for_users_is_on_their_page_and_not_on_the_advanced_one(tmp_path: Path):
    app = app_in(tmp_path, {"service:jellyfin": frozenset({USER})})

    assert "jellyfin.example.org" in as_user(client(app, LAN_PORT)).get("/home").text
    assert "jellyfin.example.org" not in as_advanced(client(app, LAN_PORT)).get("/home").text


def test_the_page_follows_the_table_without_a_restart(tmp_path: Path):
    app = app_in(tmp_path)
    web = client(app, PUBLIC_PORT)

    assert "jellyfin.example.org" not in web.get("/home").text

    (tmp_path / "access_owner.yml").write_text(
        render_overrides({"service:jellyfin": frozenset({ANONYMOUS})}), encoding="utf-8"
    )

    assert "jellyfin.example.org" in web.get("/home").text


def test_the_language_is_chosen_and_remembered(tmp_path: Path):
    reply = client(app_in(tmp_path), PUBLIC_PORT).get("/home?lang=en")

    assert "Sign in" in reply.text and reply.headers["set-cookie"]
