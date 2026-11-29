"""
`aistack.vigil.self_monitoring` (CADRAGE 2026-11-29,
auto-detection-pannes-pipeline-rendu, point 7): the vigil's own watch of
`console_render`/`health_render`, read independently of whether either
render has ever actually produced a page.
"""

from __future__ import annotations

from pathlib import Path

from aistack.vigil.self_monitoring import WATCHED, advance, failing, finding, read_state, record

NOW = "2026-11-29T12:00:00+00:00"
LATER = "2026-11-29T12:15:00+00:00"


# --------------------------------------------------------------------
# advance — the pure state transition
# --------------------------------------------------------------------


def test_a_first_ever_check_sets_since_to_now_whatever_the_outcome():
    assert advance(None, True, "", NOW) == {"ok": True, "at": NOW, "since": NOW, "detail": ""}
    assert advance(None, False, "boom", NOW) == {"ok": False, "at": NOW, "since": NOW, "detail": "boom"}


def test_a_status_that_holds_keeps_the_earlier_since():
    previous = {"ok": False, "at": NOW, "since": NOW, "detail": "boom"}

    advanced = advance(previous, False, "boom again", LATER)

    assert advanced == {"ok": False, "at": LATER, "since": NOW, "detail": "boom again"}


def test_a_status_that_changes_moves_since_to_now():
    previous = {"ok": False, "at": NOW, "since": NOW, "detail": "boom"}

    advanced = advance(previous, True, "", LATER)

    assert advanced == {"ok": True, "at": LATER, "since": LATER, "detail": ""}


def test_an_ok_record_never_carries_a_detail_even_if_one_is_passed():
    assert advance(None, True, "stray text", NOW)["detail"] == ""


# --------------------------------------------------------------------
# record / read_state — the persisted side
# --------------------------------------------------------------------


def test_record_persists_and_read_state_reads_it_back(tmp_path: Path):
    path = tmp_path / "self-monitoring.json"

    record("aistack.cli.console_render", False, "ValueError: boom", NOW, path)

    assert read_state(path) == {
        "aistack.cli.console_render": {"ok": False, "at": NOW, "since": NOW, "detail": "ValueError: boom"}
    }


def test_record_keeps_every_watched_module_s_own_record(tmp_path: Path):
    path = tmp_path / "self-monitoring.json"

    record("aistack.cli.console_render", False, "boom", NOW, path)
    record("aistack.cli.health_render", True, "", NOW, path)

    state = read_state(path)
    assert state["aistack.cli.console_render"]["ok"] is False
    assert state["aistack.cli.health_render"]["ok"] is True


def test_record_advances_from_the_file_s_own_previous_state(tmp_path: Path):
    path = tmp_path / "self-monitoring.json"
    record("aistack.cli.console_render", False, "boom", NOW, path)

    record("aistack.cli.console_render", False, "boom again", LATER, path)

    assert read_state(path)["aistack.cli.console_render"]["since"] == NOW


def test_read_state_of_an_absent_file_is_empty(tmp_path: Path):
    assert read_state(tmp_path / "absent.json") == {}


def test_read_state_of_a_damaged_file_is_empty(tmp_path: Path):
    path = tmp_path / "self-monitoring.json"
    path.write_text("{not json", encoding="utf-8")

    assert read_state(path) == {}


# --------------------------------------------------------------------
# failing
# --------------------------------------------------------------------


def test_failing_is_empty_when_nothing_has_been_checked_yet():
    assert failing({}) == ()


def test_failing_lists_only_the_not_ok_watched_modules_in_their_own_order():
    state = {
        "aistack.cli.health_render": {"ok": False},
        "aistack.cli.console_render": {"ok": False},
    }

    assert failing(state) == WATCHED  # health_render, then console_render — WATCHED's own order


def test_failing_excludes_an_ok_module():
    assert failing({"aistack.cli.console_render": {"ok": True}, "aistack.cli.health_render": {"ok": False}}) == (
        "aistack.cli.health_render",
    )


# --------------------------------------------------------------------
# finding — the RuntimeFinding built for a failing module
# --------------------------------------------------------------------


def test_finding_names_the_module_and_carries_the_detail_as_evidence():
    built = finding("aistack.cli.console_render", {"since": NOW, "detail": "ValueError: boom\nsecond line"})

    assert built.subject == "self_monitoring:aistack.cli.console_render"
    assert NOW in built.interpretation
    assert [line.entry.text for line in built.evidence] == ["ValueError: boom", "second line"]


def test_finding_with_no_captured_detail_still_cites_some_evidence():
    built = finding("aistack.cli.health_render", {"since": NOW, "detail": ""})

    assert built.evidence
