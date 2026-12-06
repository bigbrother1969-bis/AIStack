"""
The read-and-diagnose cards of the advanced console (`ADR-0038`, B5): taken from the table, for what that profile reaches.
"""

from __future__ import annotations

from aistack.access import ADMIN, ADVANCED, SCREENS, USER, build_table
from aistack.access.home import diagnostic_screens


def ids(rows):
    return [row.entry.id for row in rows]


def test_an_advanced_person_is_offered_the_diagnostic_screens_and_nothing_else():
    found = ids(diagnostic_screens(build_table(SCREENS), ADVANCED, frozenset(), True))

    assert "security" in found and "troubleshooting" in found and "timemachine" in found
    assert "simple" not in found and "dock" not in found and "access-settings" not in found


def test_what_the_owner_closes_to_advanced_leaves_the_block():
    table = build_table(SCREENS, {"security": frozenset()})

    assert "security" not in ids(diagnostic_screens(table, ADVANCED, frozenset(), True))


def test_a_user_is_offered_none_of_them():
    assert diagnostic_screens(build_table(SCREENS), USER, frozenset(), True) == ()


def test_the_screens_of_the_local_network_are_left_out_of_the_public_address():
    found = ids(diagnostic_screens(build_table(SCREENS), ADVANCED, frozenset({"/security"}), False))

    assert "security" not in found and "troubleshooting" in found


def test_an_administrator_is_offered_them_too_when_asked():
    assert "security" in ids(diagnostic_screens(build_table(SCREENS), ADMIN, frozenset(), True))
