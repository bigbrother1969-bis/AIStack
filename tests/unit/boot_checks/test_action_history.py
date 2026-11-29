"""The journal of actions executed from the catalogue (level 2 of the autonomy axis), next to `boot_checks.history`."""

from __future__ import annotations

from pathlib import Path

import pytest

from aistack.boot_checks.action_history import ActionEvent, read_action_history, record_action


def test_an_empty_journal_reads_as_no_events(tmp_path: Path) -> None:
    assert read_action_history(tmp_path) == ()


def test_recorded_events_read_back_in_order(tmp_path: Path) -> None:
    record_action(tmp_path, None, ActionEvent("2026-11-29T18:01:00+00:00", "a.service", "fabrice", "ok"))
    record_action(tmp_path, None, ActionEvent("2026-11-29T18:02:00+00:00", "b.service", "fabrice", "refused", "plus en échec"))

    found = read_action_history(tmp_path)

    assert found == (
        ActionEvent("2026-11-29T18:01:00+00:00", "a.service", "fabrice", "ok"),
        ActionEvent("2026-11-29T18:02:00+00:00", "b.service", "fabrice", "refused", "plus en échec"),
    )


def test_a_companion_host_gets_its_own_journal(tmp_path: Path) -> None:
    record_action(tmp_path, None, ActionEvent("2026-11-29T18:01:00+00:00", "a.service", "fabrice", "ok"))
    record_action(tmp_path, "raspberry", ActionEvent("2026-11-29T18:02:00+00:00", "b.service", "fabrice", "ok"))

    assert len(read_action_history(tmp_path, None)) == 1
    assert len(read_action_history(tmp_path, "raspberry")) == 1
    assert read_action_history(tmp_path, "raspberry")[0].unit == "b.service"


def test_a_host_name_that_is_not_plain_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        record_action(tmp_path, "../etc", ActionEvent("2026-11-29T18:01:00+00:00", "a.service", "fabrice", "ok"))


def test_the_journal_is_bounded_to_max_lines(tmp_path: Path) -> None:
    from aistack.boot_checks.action_history import MAX_LINES

    total = MAX_LINES + 10

    for index in range(total):
        record_action(tmp_path, None, ActionEvent(f"line-{index:05d}", "a.service", "fabrice", "ok"))

    found = read_action_history(tmp_path)

    assert len(found) == MAX_LINES
    # The oldest were dropped, not the newest.
    assert found[0].at == f"line-{10:05d}"
    assert found[-1].at == f"line-{total - 1:05d}"


def test_a_line_that_cannot_be_read_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "boot-actions-history.jsonl"
    path.write_text('{"at": "2026-11-29T18:01:00+00:00", "unit": "a.service", "status": "ok"}\nnot json\n', encoding="utf-8")

    assert len(read_action_history(tmp_path)) == 1
