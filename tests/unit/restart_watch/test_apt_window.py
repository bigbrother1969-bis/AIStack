"""
The watch reopens its window after an apt run (ADR-0025 § 8): a container an
`apt upgrade` stopped, with no start of Docker or of the machine, is started
again. The cases are the morning of 2026-12-07, minus the reboot.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import BOOT, at, container

from aistack.cli.restart_watch import Watch, run_cycle
from aistack.restart_watch import journal
from aistack.restart_watch.act import Outcome
from aistack.restart_watch.apt import AptReader, AptRun, parse_runs, traced_directory
from aistack.restart_watch.definition import RestartWatchDefinition
from aistack.restart_watch.detect import LEFT_BEHIND

BOOT_TIME = BOOT.timestamp()


def line(at_: str, ended: str | None, **counts: int) -> str:
    return json.dumps({"at": at_, "host": "msi", "kind": "apt", "ended": ended, "commandline": "apt upgrade", "counts": counts})


def test_only_a_run_that_changed_packages_counts():
    lines = [
        line("2026-12-07T08:30:00+00:00", "2026-12-07T08:31:00+00:00", upgrade=4),
        line("2026-12-07T09:00:00+00:00", "2026-12-07T09:00:05+00:00"),
        json.dumps({"at": "2026-12-07T09:10:00+00:00", "kind": "package", "action": "upgrade"}),
        "not json at all apt",
        line("2026-12-07T10:00:00+00:00", None, install=1),
    ]

    runs = parse_runs(lines)

    assert [run.started.hour for run in runs] == [8, 10]
    assert runs[1].ended.hour == 10 and runs[1].ended.minute == 30


def test_the_reader_follows_the_file_and_keeps_the_last_reading_when_it_goes(tmp_path: Path):
    events = tmp_path / "events.jsonl"
    events.write_text(line("2026-12-07T08:30:00+00:00", "2026-12-07T08:31:00+00:00", upgrade=4) + "\n")
    reader = AptReader(tmp_path)

    assert len(reader.runs()) == 1

    with events.open("a") as stream:
        stream.write(line("2026-12-07T09:30:00+00:00", "2026-12-07T09:31:00+00:00", install=2) + "\n")

    assert len(reader.runs()) == 2

    events.unlink()

    assert len(reader.runs()) == 2
    assert AptReader(None).runs() == ()


def test_the_traced_host_is_the_one_named_like_the_machine(tmp_path: Path):
    declaration = tmp_path / "hosts.yml"
    declaration.write_text("hosts:\n  msi:\n    directory: hosts/msi\n  raspberry:\n    directory: hosts/raspberry\n")

    assert traced_directory(tmp_path, "MSI.local", declaration) == tmp_path / "hosts/msi"
    assert traced_directory(tmp_path, "other", declaration) is None
    assert traced_directory(tmp_path, "msi", tmp_path / "missing.yml") is None


class Restarts:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, order, probes, wait, dry_run=False):
        self.calls.append(tuple(order))

        return tuple(Outcome(name, True, "running") for name in order)


def left(name: str, finished: float, policy: str = "unless-stopped"):
    return container(name, running=False, finished=finished, policy=policy)


def cycle(watch: Watch, generated: Path, restart: Restarts, facts, runs, after: float):
    return run_cycle(
        watch, RestartWatchDefinition(), tuple(facts), frozenset(),
        now=BOOT_TIME + after, generated=generated, dry_run=False, ignore_window=False,
        restart=restart, apt_runs=tuple(runs),
    )


RUN = AptRun(at(3500), at(3560))


def test_an_apt_run_reopens_the_window_for_the_containers_it_stopped(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("qbittorrent", 3540), left("mularr", 3562)]

    assert cycle(watch, tmp_path, restart, facts, [RUN], 3700) == []

    written = cycle(watch, tmp_path, restart, facts, [RUN], 3730)

    assert restart.calls == [("mularr", "qbittorrent")]
    assert {(entry.event, entry.reasons) for entry in written} == {(journal.RESTARTED, (LEFT_BEHIND,))}
    assert journal.read_state(tmp_path)["apt"]["window_open"] is True


def test_without_an_apt_run_the_same_container_is_left_alone(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("qbittorrent", 3540)]

    cycle(watch, tmp_path, restart, facts, [], 3700)
    cycle(watch, tmp_path, restart, facts, [], 3730)

    assert restart.calls == []
    assert journal.read_state(tmp_path)["stuck"] == []


def test_a_container_stopped_before_the_run_or_well_after_it_is_the_owners(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("long-ago", 100), left("just-before", 3380), left("later", 3900)]

    cycle(watch, tmp_path, restart, facts, [RUN], 3700)
    cycle(watch, tmp_path, restart, facts, [RUN], 3730)

    assert restart.calls == []


def test_a_run_before_the_watch_began_is_the_starts_business(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME + 4000), Restarts()
    facts = [left("qbittorrent", 3540)]

    cycle(watch, tmp_path, restart, facts, [RUN], 6000)
    cycle(watch, tmp_path, restart, facts, [RUN], 6030)

    assert restart.calls == []


def test_the_window_after_a_run_closes_after_its_time(tmp_path: Path):
    watch, restart = Watch(started=BOOT_TIME), Restarts()
    facts = [left("qbittorrent", 3540)]

    cycle(watch, tmp_path, restart, facts, [RUN], 3700)
    cycle(watch, tmp_path, restart, facts, [RUN], 3700 + 1800 + 60)
    cycle(watch, tmp_path, restart, facts, [RUN], 3700 + 1800 + 90)

    assert restart.calls == []
    assert journal.read_state(tmp_path)["apt"]["window_open"] is False
