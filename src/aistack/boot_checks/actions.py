"""
Executing the first entry of the actions catalogue (level 2 of the
autonomy axis, `CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`):
restarting a systemd unit AIStack has itself found failed. The code decides
what may run, never the AI — this module only writes the request and waits
for the host's own answer; it holds no privilege of its own.

A request is a small JSON file dropped under `<generated>/boot-actions/`;
`aistack-boot-actions` (the host's own root unit, `deploy/boot-actions/`)
picks it up, revalidates the unit against a fresh read of what is actually
failed — never trusting what this module sends — and writes a result file
back. This module only polls for that file, up to `TIMEOUT_SECONDS`.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

DIRECTORY = "boot-actions"
POLL_INTERVAL_SECONDS = 0.2
TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class ActionResult:
    """What the host answered — or `timeout` when it never did in time. Never a
    guess: a `timeout` says only that no answer arrived here, not that nothing
    happened on the host."""

    status: str  # "ok" | "refused" | "error" | "timeout"
    detail: str = ""
    finished_at: str = ""


def request_restart_unit(
    generated_dir: Path,
    unit: str,
    requested_by: str,
    *,
    timeout: float = TIMEOUT_SECONDS,
    poll_interval: float = POLL_INTERVAL_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> ActionResult:
    """
    Ask the host to restart `unit`, and wait up to `timeout` seconds for its
    answer. The host revalidates `unit` itself before acting; this call never
    runs anything on its own, and never retries past the deadline — a later
    click starts a fresh request.
    """

    folder = generated_dir / DIRECTORY
    folder.mkdir(parents=True, exist_ok=True)
    request_id = uuid.uuid4().hex
    request_path = folder / f"request-{request_id}.json"
    result_path = folder / f"result-{request_id}.json"

    request_path.write_text(
        json.dumps(
            {
                "action": "restart_unit",
                "unit": unit,
                "requested_by": requested_by,
                "requested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        + "\n",
        encoding="utf-8",
    )

    deadline = clock() + timeout

    while clock() < deadline:
        try:
            raw = result_path.read_text(encoding="utf-8")
        except OSError:
            sleep(poll_interval)
            continue

        try:
            found = json.loads(raw)
        except ValueError:
            break

        return ActionResult(
            status=str(found.get("status", "error")),
            detail=str(found.get("detail", "")),
            finished_at=str(found.get("finished_at", "")),
        )

    return ActionResult(status="timeout")
