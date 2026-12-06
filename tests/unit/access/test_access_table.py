"""
The access table (`ADR-0038`, B1): who reaches which screen and which service of the house.

Pure model and file tests, then the one check that needs the application: the catalogue and the routers it
includes name the same screens.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aistack.access import (
    ADMIN,
    ADVANCED,
    ANONYMOUS,
    SCREEN,
    SCREENS,
    SERVICE,
    TICKABLE,
    USER,
    Entry,
    allowed_by,
    build_table,
    load_overrides,
    render_overrides,
    service_entries,
)
from aistack.access.model import slug
from aistack.architecture.cmdb_definition import CmdbProbeTargetDefinition
from aistack.architecture.yaml.cmdb_targets_store import load_cmdb_probe_targets_yaml


def targets() -> tuple[CmdbProbeTargetDefinition, ...]:
    return (
        CmdbProbeTargetDefinition("Jellyfin", "https://jellyfin.example.org", "Divertissement & Bureau"),
        CmdbProbeTargetDefinition("EmulatorJS / ROMM", "https://games.example.org"),
        CmdbProbeTargetDefinition("Pi-hole", "https://pihole.example.org/admin", "Administration"),
    )


def table(overrides: dict[str, frozenset[str]] | None = None):
    return build_table((*SCREENS, *service_entries(targets())), overrides)


def test_the_limit_of_an_entry_is_the_profiles_from_its_lowest_up():
    assert allowed_by(ANONYMOUS) == {ANONYMOUS, USER, ADVANCED}
    assert allowed_by(USER) == {USER, ADVANCED}
    assert allowed_by(ADVANCED) == {ADVANCED}
    assert allowed_by(ADMIN) == frozenset()
    assert TICKABLE == (ANONYMOUS, USER, ADVANCED)


def test_an_entry_cannot_ship_open_below_what_its_code_allows():
    with pytest.raises(ValueError, match="below its lowest profile"):
        Entry("x", SCREEN, lowest=ADVANCED, default=frozenset({USER}))


def test_an_entry_refuses_what_it_does_not_know():
    with pytest.raises(ValueError, match="unknown kind"):
        Entry("x", "gadget", lowest=ADVANCED)
    with pytest.raises(ValueError, match="unknown lowest"):
        Entry("x", SCREEN, lowest="root")
    with pytest.raises(ValueError, match="no id"):
        Entry(" ", SCREEN, lowest=ADVANCED)


def test_an_id_listed_twice_is_refused():
    entry = Entry("same", SCREEN, lowest=ADVANCED)

    with pytest.raises(ValueError, match="twice: same"):
        build_table((entry, entry))


def test_the_catalogue_is_well_formed():
    identifiers = [entry.id for entry in SCREENS]

    assert len(identifiers) == len(set(identifiers))
    assert all(entry.kind == SCREEN and (entry.prefix or entry.path) for entry in SCREENS)


def test_a_name_becomes_an_id_without_accent_or_punctuation():
    assert slug("EmulatorJS / ROMM") == "emulatorjs-romm"
    assert slug("Contrôles du démarrage") == "controles-du-demarrage"
    assert slug("Pi-hole") == "pi-hole"
    assert slug("???") == ""


def test_services_become_entries_closed_to_all_but_administrators():
    found = service_entries(targets())

    assert [entry.id for entry in found] == ["service:jellyfin", "service:emulatorjs-romm", "service:pi-hole"]
    assert all(entry.kind == SERVICE and entry.default == frozenset() for entry in found)
    assert found[0].category == "Divertissement & Bureau" and found[1].category == ""
    assert found[0].url == "https://jellyfin.example.org"


def test_two_services_with_the_same_name_get_two_ids():
    twice = (CmdbProbeTargetDefinition("Wiki", "https://a"), CmdbProbeTargetDefinition("wiki", "https://b"))

    assert [entry.id for entry in service_entries(twice)] == ["service:wiki", "service:wiki-2"]


def test_by_default_nobody_without_a_session_reaches_anything_but_the_help():
    reached = {row.entry.id for row in table().visible_to(ANONYMOUS)}

    assert reached == {"help"}


def test_by_default_a_user_has_the_simplified_console_the_question_and_the_help():
    reached = {row.entry.id for row in table().visible_to(USER)}

    assert reached == {"simple", "ask", "help"}


def test_by_default_an_advanced_person_reads_and_diagnoses_but_does_not_configure():
    reached = {row.entry.id for row in table().visible_to(ADVANCED, SCREEN)}

    assert {"simple", "ask"} <= reached
    assert {"security", "troubleshooting", "boot-check", "restart-watch", "linux-services"} <= reached
    assert {"footprint", "timemachine", "arrivals", "health", "architecture", "help"} <= reached
    assert not reached & {"dock", "priority", "selection", "network-discovery", "ai-engines", "console"}


def test_an_administrator_reaches_everything_even_what_the_table_does_not_know():
    assert all(table().allows(row.entry.id, ADMIN) for row in table().rows)
    assert table().allows("nothing-like-it", ADMIN)


def test_nobody_else_reaches_what_the_table_does_not_know():
    for profile in (ANONYMOUS, USER, ADVANCED):
        assert not table().allows("nothing-like-it", profile)


def test_a_revoked_person_and_an_unknown_profile_reach_nothing():
    assert not table().allows("help", None)
    assert not table().allows("help", "root")


def test_an_administrator_can_open_a_service_to_a_profile():
    opened = table({"service:jellyfin": frozenset({USER, ADVANCED})})

    assert opened.allows("service:jellyfin", USER) and opened.allows("service:jellyfin", ADVANCED)
    assert not opened.allows("service:jellyfin", ANONYMOUS)
    assert not opened.allows("service:pi-hole", USER)


def test_an_administrator_can_open_a_service_to_the_public():
    assert table({"service:jellyfin": frozenset({ANONYMOUS})}).allows("service:jellyfin", ANONYMOUS)


def test_nothing_ticked_can_open_a_screen_beyond_its_code():
    everyone = frozenset(TICKABLE)
    opened = table({"security": everyone})
    row = opened.row("security")

    assert row is not None and row.audience == everyone and row.effective == {ADVANCED}
    assert row.clamped
    assert not opened.allows("security", ANONYMOUS) and not opened.allows("security", USER)
    assert opened.allows("security", ADVANCED)


def test_an_administrator_can_close_what_ships_open():
    closed = table({"help": frozenset()})

    assert not closed.allows("help", ANONYMOUS) and not closed.allows("help", USER)
    assert closed.allows("help", ADMIN)


def test_what_the_file_does_not_say_keeps_the_default():
    assert table({"service:jellyfin": frozenset({USER})}).allows("security", ADVANCED)


def test_an_entry_the_table_no_longer_knows_is_ignored_and_said():
    stale = table({"service:gone": frozenset({USER}), "security": frozenset({ADVANCED})})

    assert stale.unknown == ("service:gone",)
    assert stale.row("service:gone") is None
    assert not stale.allows("service:gone", USER)


def test_the_services_are_grouped_by_category_in_the_order_they_come():
    groups = table().grouped(SERVICE)

    assert [category for category, _ in groups] == ["Divertissement & Bureau", "", "Administration"]
    assert [row.entry.name for row in groups[0][1]] == ["Jellyfin"]


def test_the_choices_file_may_be_missing_or_empty(tmp_path: Path):
    empty = tmp_path / "access_owner.yml"
    empty.write_text("", encoding="utf-8")

    assert load_overrides(tmp_path / "absent.yml") == {}
    assert load_overrides(empty) == {}
    empty.write_text("access:\n", encoding="utf-8")
    assert load_overrides(empty) == {}


def test_the_choices_survive_being_written_and_read(tmp_path: Path):
    choices = {
        "service:jellyfin": frozenset({USER, ADVANCED}),
        "help": frozenset(),
        "service:emulatorjs-romm": frozenset({ANONYMOUS}),
    }
    path = tmp_path / "access_owner.yml"
    path.write_text(render_overrides(choices), encoding="utf-8")

    assert load_overrides(path) == choices
    assert path.read_text(encoding="utf-8").startswith("# AIStack")
    assert "service:jellyfin: [user, advanced]" in path.read_text(encoding="utf-8")


def test_the_choices_are_written_in_a_fixed_order():
    first = render_overrides({"b": frozenset({ADVANCED, USER}), "a": frozenset()})
    second = render_overrides({"a": frozenset(), "b": frozenset({USER, ADVANCED})})

    assert first == second
    assert first.index("a: []") < first.index("b: [user, advanced]")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("access:\n  security: [admin]\n", "security names admin"),
        ("access:\n  security: advanced\n", "must be a list"),
        ("- security\n", "expected a mapping"),
        ("access: [a]\n", "`access` must be a mapping"),
    ],
)
def test_a_wrong_choices_file_is_refused_and_says_where(tmp_path: Path, text: str, message: str):
    path = tmp_path / "access_owner.yml"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_overrides(path)


def test_a_probe_target_may_carry_the_owners_category(tmp_path: Path):
    path = tmp_path / "cmdb_probe_targets.yml"
    path.write_text(
        "targets:\n"
        "  - name: Jellyfin\n    url: https://j.example.org\n    category: \"Divertissement & Bureau\"\n"
        "  - name: Pi-hole\n    url: https://p.example.org\n",
        encoding="utf-8",
    )

    found = load_cmdb_probe_targets_yaml(path)

    assert [target.category for target in found] == ["Divertissement & Bureau", ""]


def test_the_catalogue_and_the_routers_of_the_application_name_the_same_screens(tmp_path: Path):
    from aistack.i18n import Language, Languages
    from aistack.web.app import create_app
    from aistack.web.exposure import Listeners

    languages = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))
    app = create_app(tmp_path, Listeners(public_port=8183, lan_port=8186), languages)
    mounted = {prefix for prefix, _router, _guard in app.state.routers if prefix}
    catalogued = {entry.prefix for entry in SCREENS if entry.prefix}

    assert mounted - catalogued == set(), "a screen is mounted that the access table does not list"
    assert catalogued - mounted == set(), "the access table lists a screen no router serves"
