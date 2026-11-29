"""`aistack-boot-actions`: the host's own root unit for the actions catalogue (level 2 of the autonomy axis)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


from aistack import boot_actions as unit

NOW = datetime(2026, 11, 29, 18, 0, tzinfo=timezone.utc)


def test_currently_failed_is_names_only() -> None:
    text = "recours-collecte.service loaded failed failed Recours thing\nbar.mount loaded failed failed Bar\n"

    assert unit.currently_failed(text) == {"recours-collecte.service", "bar.mount"}
    assert unit.currently_failed("") == set()


def _answers(monkeypatch, failed_before: str, failed_after: str | None = None) -> list[tuple[str, ...]]:
    """Two reads of `systemctl --failed` (before, after) and the restart in between; records every command run."""

    calls: list[tuple[str, ...]] = []
    answers = iter([failed_before, "", failed_after if failed_after is not None else failed_before])

    def run(command: tuple[str, ...]) -> str:
        calls.append(command)
        return next(answers)

    monkeypatch.setattr(unit, "_run", run)
    return calls


def test_restarts_a_unit_that_is_really_failed_and_says_ok(monkeypatch) -> None:
    calls = _answers(monkeypatch, "recours-collecte.service loaded failed failed X\n", "")

    found = unit.handle({"action": "restart_unit", "unit": "recours-collecte.service"})

    assert found["status"] == "ok"
    assert calls == [unit.FAILED_UNITS, ("systemctl", "restart", "recours-collecte.service"), unit.FAILED_UNITS]


def test_refuses_a_unit_no_longer_failed_never_trusting_the_request(monkeypatch) -> None:
    """The point of revalidating: a unit the web side believed was failing a moment ago
    may already have recovered — the host never acts on the request's own say-so."""

    calls = _answers(monkeypatch, "")  # nothing is failed any more

    found = unit.handle({"action": "restart_unit", "unit": "recours-collecte.service"})

    assert found["status"] == "refused"
    assert "no longer reported" in found["detail"]
    assert calls == [unit.FAILED_UNITS]  # never restarted


def test_refuses_an_action_outside_the_closed_catalogue(monkeypatch) -> None:
    calls = _answers(monkeypatch, "recours-collecte.service loaded failed failed X\n")

    found = unit.handle({"action": "delete_everything", "unit": "recours-collecte.service"})

    assert found["status"] == "refused"
    assert calls == []  # not even the revalidation read ran


def test_refuses_a_name_that_is_not_a_unit(monkeypatch) -> None:
    calls = _answers(monkeypatch, "")

    for bad in ("; rm -rf /", "../etc/passwd", "service", 42):
        found = unit.handle({"action": "restart_unit", "unit": bad})
        assert found["status"] == "refused"

    assert calls == []


def test_an_unreadable_request_is_an_error_not_a_crash() -> None:
    assert unit.handle("not a dict")["status"] == "error"
    assert unit.handle(None)["status"] == "error"


def test_still_failed_after_restarting_is_an_error(monkeypatch) -> None:
    _answers(monkeypatch, "recours-collecte.service loaded failed failed X\n", "recours-collecte.service loaded failed failed X\n")

    found = unit.handle({"action": "restart_unit", "unit": "recours-collecte.service"})

    assert found["status"] == "error"
    assert "still failed" in found["detail"]


def test_a_command_that_fails_is_an_error_with_its_own_message(monkeypatch) -> None:
    def run(command: tuple[str, ...]) -> str:
        if command == unit.FAILED_UNITS:
            return "recours-collecte.service loaded failed failed X\n"
        raise OSError("Access denied")

    monkeypatch.setattr(unit, "_run", run)

    found = unit.handle({"action": "restart_unit", "unit": "recours-collecte.service"})

    assert found["status"] == "error" and found["detail"] == "Access denied"


def test_process_answers_every_unanswered_request_once(tmp_path: Path, monkeypatch) -> None:
    import os

    _answers(monkeypatch, "a.service loaded failed failed X\n", "")
    request = tmp_path / "request-1.json"
    request.write_text(json.dumps({"action": "restart_unit", "unit": "a.service"}), encoding="utf-8")
    os.utime(request, (NOW.timestamp(), NOW.timestamp()))

    handled = unit.process(tmp_path, NOW)

    assert handled == 1
    result = json.loads((tmp_path / "result-1.json").read_text(encoding="utf-8"))
    assert result["status"] == "ok"

    # A second pass does nothing more: the result already exists.
    assert unit.process(tmp_path, NOW) == 0


def test_a_stale_request_is_dropped_without_acting(tmp_path: Path, monkeypatch) -> None:
    calls = _answers(monkeypatch, "a.service loaded failed failed X\n")
    request = tmp_path / "request-1.json"
    request.write_text(json.dumps({"action": "restart_unit", "unit": "a.service"}), encoding="utf-8")
    old = (NOW - unit.STALE_AFTER - timedelta(seconds=1)).timestamp()
    import os

    os.utime(request, (old, old))

    assert unit.process(tmp_path, NOW) == 0
    assert calls == []
    assert not (tmp_path / "result-1.json").exists()


def test_a_request_and_its_result_older_than_prune_after_are_removed(tmp_path: Path, monkeypatch) -> None:
    _answers(monkeypatch, "")
    request = tmp_path / "request-old.json"
    result = tmp_path / "result-old.json"
    request.write_text("{}", encoding="utf-8")
    result.write_text("{}", encoding="utf-8")
    old = (NOW - unit.PRUNE_AFTER - timedelta(seconds=1)).timestamp()
    import os

    os.utime(request, (old, old))
    os.utime(result, (old, old))

    unit.process(tmp_path, NOW)

    assert not request.exists()
    assert not result.exists()
