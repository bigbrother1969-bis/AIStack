"""
The apt runs of this machine, read from what the host collector records (`ADR-0020`), for `ADR-0025` § 8.

The collector writes `hosts/<host>/events.jsonl`, one JSON object per line;
an `apt` line gives the start (`at`), the end (`ended`) and, per action, how
many packages it touched (`counts`). Only a run that installed, upgraded,
removed or downgraded something counts: `apt update` touches nothing.
"""

from __future__ import annotations

import json
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from aistack.hosts.records import load_hosts_declaration

EVENTS_FILE = "events.jsonl"
# A run whose end was not recorded is taken to last this long.
OPEN_RUN = timedelta(minutes=30)
CHANGES = ("install", "upgrade", "remove", "purge", "reinstall", "downgrade")
# A container stopped by a run may be written down a little before the run's
# own start, or after its end (the daemon restarts, the units follow).
LEAD = timedelta(seconds=60)
TRAIL = timedelta(seconds=300)


@dataclass(frozen=True)
class AptRun:
    started: datetime
    ended: datetime


def _instant(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None

    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse_runs(lines: Iterable[str]) -> tuple[AptRun, ...]:
    """The apt runs that changed packages, oldest first."""

    runs: list[AptRun] = []

    for line in lines:
        if '"apt"' not in line:
            continue

        try:
            event = json.loads(line)
        except ValueError:
            continue

        if not isinstance(event, dict) or event.get("kind") != "apt":
            continue

        started = _instant(event.get("at"))
        counts = event.get("counts")

        if started is None or not isinstance(counts, dict) or not any(counts.get(name) for name in CHANGES):
            continue

        ended = _instant(event.get("ended")) if event.get("ended") else None
        runs.append(AptRun(started, max(ended or started + OPEN_RUN, started)))

    return tuple(sorted(runs, key=lambda run: run.started))


def reach(run: AptRun) -> tuple[datetime, datetime]:
    """The moments a container stopped by this run may have stopped at."""

    return run.started - LEAD, run.ended + TRAIL


def traced_directory(generated: Path, hostname: str | None = None, declaration: Path | None = None) -> Path | None:
    """The directory of the traced host that carries this machine's name, or None."""

    name = (hostname if hostname is not None else socket.gethostname()).split(".")[0].lower()

    try:
        hosts = load_hosts_declaration(generated, declaration).hosts
    except (OSError, ValueError, yaml.YAMLError):
        return None

    return next((host.directory for host in hosts if host.name.lower() == name), None)


class AptReader:
    """Reads the runs again only when the file changed (the watch asks every 30 seconds)."""

    def __init__(self, directory: Path | None) -> None:
        self.directory = directory
        self._key: tuple[int, int] | None = None
        self._runs: tuple[AptRun, ...] = ()

    def runs(self) -> tuple[AptRun, ...]:
        if self.directory is None:
            return ()

        path = self.directory / EVENTS_FILE

        try:
            status = path.stat()
            key = (status.st_mtime_ns, status.st_size)

            if key != self._key:
                with path.open(encoding="utf-8") as stream:
                    self._runs = parse_runs(stream)

                self._key = key
        except OSError:
            pass  # the last good reading stands: a disk not mounted is not an empty history

        return self._runs
