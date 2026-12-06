"""
The access page's form read back into choices (`ADR-0038`, B3): only what differs from the default is kept, and
nothing past what the code allows.
"""

from __future__ import annotations

from aistack.access import (
    ADVANCED,
    ANONYMOUS,
    SCREENS,
    USER,
    build_table,
    service_entries,
)
from aistack.access.form import box_name, choices_from_form, describe_changes
from aistack.architecture.cmdb_definition import CmdbProbeTargetDefinition


def table():
    services = service_entries((CmdbProbeTargetDefinition("Jellyfin", "https://j.example.org", "Divertissement"),))

    return build_table((*SCREENS, *services))


def defaults(of) -> dict[str, str]:
    """The form a page shows when nothing was touched: every box that is ticked by default."""

    return {box_name(row.entry.id, profile): "on" for row in of.rows for profile in row.effective}


def test_a_form_that_changes_nothing_keeps_nothing():
    assert choices_from_form(table(), defaults(table())) == {}


def test_ticking_a_service_keeps_that_choice_alone():
    form = defaults(table()) | {box_name("service:jellyfin", USER): "on"}

    assert choices_from_form(table(), form) == {"service:jellyfin": frozenset({USER})}


def test_unticking_what_ships_open_keeps_a_closed_entry():
    form = defaults(table())
    del form[box_name("help", ANONYMOUS)]

    assert choices_from_form(table(), form) == {"help": frozenset({USER, ADVANCED})}


def test_a_box_past_what_the_code_allows_counts_for_nothing():
    form = defaults(table()) | {box_name("security", ANONYMOUS): "on", box_name("security", USER): "on"}

    assert choices_from_form(table(), form) == {}


def test_an_entry_with_no_box_at_all_is_closed_to_all_but_administrators():
    form = {key: value for key, value in defaults(table()).items() if not key.startswith("box__ask__")}

    assert choices_from_form(table(), form) == {"ask": frozenset()}


def test_the_changes_are_described_one_phrase_per_entry():
    new = {"service:jellyfin": frozenset({USER}), "help": frozenset({USER})}

    assert describe_changes(table(), new) == ["help -anonymous -advanced", "service:jellyfin +user"]


def test_nothing_to_say_when_nothing_changes():
    assert describe_changes(table(), {}) == []
    assert describe_changes(table(), {"security": frozenset({ADVANCED})}) == []
