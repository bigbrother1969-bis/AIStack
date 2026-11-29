"""Writing a restart request and waiting for the host's own answer (level 2 of the autonomy axis)."""

from __future__ import annotations

import json
from pathlib import Path

from aistack.boot_checks.actions import DIRECTORY, ActionResult, request_restart_unit


class _Clock:
    """A fake monotonic clock and sleep: time only moves when `sleep` is called, so a
    test never actually waits — and can assert exactly how many polls happened."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_writes_a_request_file_the_host_can_read(tmp_path: Path) -> None:
    clock = _Clock()
    request_restart_unit(tmp_path, "recours-collecte.service", "fabrice", timeout=1, poll_interval=0.1, sleep=clock.sleep, clock=clock.clock)

    requests = list((tmp_path / DIRECTORY).glob("request-*.json"))
    assert len(requests) == 1
    payload = json.loads(requests[0].read_text(encoding="utf-8"))
    assert payload["action"] == "restart_unit"
    assert payload["unit"] == "recours-collecte.service"
    assert payload["requested_by"] == "fabrice"
    assert payload["requested_at"]


def test_returns_the_host_s_result_once_it_appears(tmp_path: Path) -> None:
    clock = _Clock()
    seen_after_one_poll = {"done": False}

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        if not seen_after_one_poll["done"]:
            seen_after_one_poll["done"] = True
            [request] = (tmp_path / DIRECTORY).glob("request-*.json")
            result_path = request.with_name("result-" + request.name.removeprefix("request-"))
            result_path.write_text(json.dumps({"status": "ok", "detail": "", "finished_at": "2026-11-29T18:00:00+00:00"}), encoding="utf-8")

    found = request_restart_unit(tmp_path, "recours-collecte.service", "fabrice", timeout=5, poll_interval=0.1, sleep=sleep, clock=clock.clock)

    assert found == ActionResult("ok", "", "2026-11-29T18:00:00+00:00")


def test_a_refused_or_errored_result_comes_back_as_is(tmp_path: Path) -> None:
    clock = _Clock()

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        [request] = (tmp_path / DIRECTORY).glob("request-*.json")
        result_path = request.with_name("result-" + request.name.removeprefix("request-"))
        result_path.write_text(json.dumps({"status": "refused", "detail": "no longer reported as failed"}), encoding="utf-8")

    found = request_restart_unit(tmp_path, "unit.service", "fabrice", timeout=5, poll_interval=0.1, sleep=sleep, clock=clock.clock)

    assert found.status == "refused"
    assert "no longer reported" in found.detail


def test_never_runs_anything_if_the_host_does_not_answer_in_time(tmp_path: Path) -> None:
    clock = _Clock()

    found = request_restart_unit(tmp_path, "recours-collecte.service", "fabrice", timeout=1, poll_interval=0.2, sleep=clock.sleep, clock=clock.clock)

    assert found == ActionResult("timeout")
    # The request was written and left untouched — the next click starts a fresh one.
    assert len(list((tmp_path / DIRECTORY).glob("request-*.json"))) == 1
    assert list((tmp_path / DIRECTORY).glob("result-*.json")) == []
