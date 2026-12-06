"""
What a homepage offers (`ADR-0038`, B4): made from the table, the same layout for three contents, nothing of any state.
"""

from __future__ import annotations

from aistack.access import (
    ADMIN,
    ADVANCED,
    ANONYMOUS,
    SCREENS,
    USER,
    build_table,
    service_entries,
)
from aistack.access.home import (
    ADMIN_HOME,
    ADVANCED_HOME,
    LIGHT,
    by_category,
    href_of,
    screens_for,
    services_for,
    variant_of,
)
from aistack.architecture.cmdb_definition import CmdbProbeTargetDefinition

TARGETS = (
    CmdbProbeTargetDefinition("Jellyfin", "https://j.example.org", "Divertissement"),
    CmdbProbeTargetDefinition("Pi-hole", "https://p.example.org", ""),
    CmdbProbeTargetDefinition("Radarr", "https://r.example.org", "Téléchargements"),
)


def table(choices=None):
    return build_table((*SCREENS, *service_entries(TARGETS)), choices)


def ids(rows):
    return [row.entry.id for row in rows]


def test_each_profile_gets_its_homepage():
    assert variant_of(None) == LIGHT and variant_of(ANONYMOUS) == LIGHT and variant_of(USER) == LIGHT
    assert variant_of(ADVANCED) == ADVANCED_HOME
    assert variant_of(ADMIN) == ADMIN_HOME


def test_a_screen_leads_to_its_page_or_the_root_of_its_router():
    by_id = {entry.id: entry for entry in SCREENS}

    assert href_of(by_id["security"]) == "/security/"
    assert href_of(by_id["health"]) == "/health.html"
    assert href_of(by_id["console"]) == "/console.html"


def test_an_anonymous_person_is_offered_only_what_the_table_opens_to_them():
    screens, left_out = screens_for(table(), ANONYMOUS, frozenset(), True)

    assert ids(screens) == ["help"] and left_out == 0
    assert services_for(table(), ANONYMOUS) == ()


def test_a_service_ticked_for_a_profile_is_offered_to_it_alone():
    choices = {"service:jellyfin": frozenset({USER})}

    assert ids(services_for(table(choices), USER)) == ["service:jellyfin"]
    assert services_for(table(choices), ANONYMOUS) == ()
    assert services_for(table(choices), ADVANCED) == ()


def test_an_administrator_is_offered_every_screen_and_every_service():
    screens, _ = screens_for(table(), ADMIN, frozenset(), True)

    assert ids(screens) == [entry.id for entry in SCREENS]
    assert ids(services_for(table(), ADMIN)) == ["service:jellyfin", "service:pi-hole", "service:radarr"]


def test_a_screen_of_the_local_network_is_left_out_of_the_public_address_and_counted():
    lan = frozenset({"/security"})

    here, kept_out = screens_for(table(), ADVANCED, lan, False)
    there, none_out = screens_for(table(), ADVANCED, lan, True)

    assert "security" not in ids(here) and kept_out == 1
    assert "security" in ids(there) and none_out == 0


def test_the_unclassified_come_last():
    rows = services_for(table(), ADMIN)

    assert [category for category, _ in by_category(rows)] == ["Divertissement", "Téléchargements", ""]
