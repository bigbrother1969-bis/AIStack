"""
A container left behind (ADR-0025 § 7): stopped though its restart policy
says it should run, and stopped when the watch began or within the grace
after. The cases are the ones measured on the MSI on 2026-12-07: an
`apt upgrade` stopped qbittorrent and mularr (which share gluetun's
network) and a reboot did not bring them back.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from conftest import BOOT, at, container

from aistack.cli.restart_watch import Watch, run_cycle
from aistack.restart_watch import journal
from aistack.restart_watch.act import Outcome
from aistack.restart_watch.definition import RestartWatchDefinition
from aistack.restart_watch.detect import (
    LEFT_BEHIND,
    LEFT_BEHIND_GRACE_SECONDS,
    find_stuck,
)
from aistack.restart_watch.facts import ContainerFacts, parse_inspect

BOOT_TIME = BOOT.timestamp()


def left(
    name: str = "qbittorrent",
    *,
    finished: float = -2700,
    policy: str = "unless-stopped",
    provider: str | None = None,
) -> ContainerFacts:
    return container(name, running=False, finished=finished, policy=policy, provider=provider)


def judged(facts: list[ContainerFacts], never: list[str] | None = None) -> list[tuple[str, tuple[str, ...]]]:
    stuck = find_stuck(facts, never=never or (), left_before=at(LEFT_BEHIND_GRACE_SECONDS))

    return [(item.name, item.reasons) for item in stuck]


def test_a_stopped_container_that_should_run_was_left_behind():
    assert judged([left()]) == [("qbittorrent", (LEFT_BEHIND,))]
    assert judged([left(policy="always")]) == [("qbittorrent", (LEFT_BEHIND,))]


def test_a_container_started_on_demand_is_never_left_behind():
    for policy in ("no", "on-failure", ""):
        assert judged([left("sd-a1111", policy=policy)]) == []


def test_a_start_that_failed_with_the_others_still_counts():
    assert judged([left(finished=120)]) == [("qbittorrent", (LEFT_BEHIND,))]
    assert judged([left(finished=LEFT_BEHIND_GRACE_SECONDS)]) == [("qbittorrent", (LEFT_BEHIND,))]
    assert judged([left(finished=LEFT_BEHIND_GRACE_SECONDS + 1)]) == []


def test_a_stop_while_the_watch_runs_is_the_owners():
    assert judged([left(finished=900)]) == []


def test_without_a_moment_to_compare_with_no_stopped_container_is_judged():
    assert find_stuck([left()]) == ()


def test_the_never_list_and_the_watch_itself_are_left_alone():
    facts = [left("keep"), left("aistack-restart-watch")]

    assert judged(facts, never=["keep"]) == []


def test_only_an_exited_container_with_an_end_date_counts():
    never_started = container("a", running=False, status="created", finished=None, policy="unless-stopped")
    restarting = container("b", running=False, status="restarting", finished=-10, policy="unless-stopped")
    no_end_date = container("c", running=False, status="exited", finished=None, policy="unless-stopped")

    assert judged([never_started, restarting, no_end_date]) == []


def test_facts_carry_the_status_the_end_date_and_the_restart_policy():
    document = {
        "Id": "1" * 64,
        "Name": "/qbittorrent",
        "State": {
            "Status": "exited",
            "Running": False,
            "Restarting": False,
            "StartedAt": "2026-12-07T07:00:00.123456789Z",
            "FinishedAt": "2026-12-07T09:39:10.752518733Z",
        },
        "Config": {"Labels": {}},
        "HostConfig": {"NetworkMode": "bridge", "RestartPolicy": {"Name": "unless-stopped"}},
    }

    (facts,) = parse_inspect([document])

    assert (facts.status, facts.restart_policy, facts.running) == ("exited", "unless-stopped", False)
    assert facts.finished_at == datetime(2026, 12, 7, 9, 39, 10, 752518, tzinfo=timezone.utc)


class Restarts:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, order, probes, wait, dry_run=False):
        self.calls.append(tuple(order))

        return tuple(Outcome(name, True, "running") for name in order)


def cycle(watch: Watch, generated: Path, restart: Restarts, facts, *, after: float, ignore: bool = False):
    return run_cycle(
        watch, RestartWatchDefinition(), tuple(facts), frozenset(),
        now=BOOT_TIME + after, generated=generated, dry_run=False, ignore_window=ignore, restart=restart,
    )


def test_the_morning_case_qbittorrent_and_mularr_are_started_again_after_gluetun(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [
        container("gluetun", health="healthy"),
        left("qbittorrent", provider="gluetun"),
        left("mularr", provider="gluetun"),
    ]

    assert cycle(watch, tmp_path, restart, facts, after=60) == []

    written = cycle(watch, tmp_path, restart, facts, after=90)

    assert restart.calls == [("mularr", "qbittorrent")]
    assert [(e.event, e.container, e.reasons) for e in written] == [
        (journal.RESTARTED, "mularr", (LEFT_BEHIND,)),
        (journal.RESTARTED, "qbittorrent", (LEFT_BEHIND,)),
    ]


def test_a_provider_left_behind_is_started_before_its_dependents(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("gluetun"), left("qbittorrent", provider="gluetun")]

    cycle(watch, tmp_path, restart, facts, after=60)
    cycle(watch, tmp_path, restart, facts, after=90)

    assert restart.calls == [("gluetun", "qbittorrent")]


def test_a_container_stopped_while_the_watch_runs_is_not_touched(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("qbittorrent", finished=1000)]

    cycle(watch, tmp_path, restart, facts, after=1100)
    cycle(watch, tmp_path, restart, facts, after=1130)

    assert restart.calls == []
    assert journal.read_state(tmp_path)["stuck"] == []


def test_a_manual_run_judges_every_stopped_container_with_such_a_policy(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("qbittorrent", finished=50000)]

    cycle(watch, tmp_path, restart, facts, after=99999, ignore=True)
    cycle(watch, tmp_path, restart, facts, after=100030, ignore=True)

    assert restart.calls == [("qbittorrent",)]
