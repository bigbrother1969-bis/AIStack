#!/usr/bin/env python3
"""
aistack-boot-actions — the first entry of the actions catalogue (level 2 of
the autonomy axis, `CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`):
restarting a systemd unit AIStack has itself found failed.

One file, the Python standard library only. Installed as
`/usr/local/sbin/aistack-boot-actions`, run as root, triggered by
`aistack-boot-actions.path` whenever a new request file appears under its
requests directory (and once more by `aistack-boot-actions.service` at
start, in case one arrived while the unit was down).

    aistack-boot-actions --requests <dir>

For every `request-*.json` not yet answered, it reads the action and the
unit the web application asked for, **revalidates the unit itself** — a
fresh `systemctl --failed` read, taken again right here, never the
request's own say-so and never a snapshot the web side might be reading
from a few minutes old — and only if the unit is still there does it act.
It then reads the unit's state once more and writes a `result-<id>.json`
next to the request: the outcome, never a log line. A request the web side
has clearly stopped waiting for (older than `STALE_AFTER`) is dropped
unanswered rather than acted on late and by surprise.

The actions it can take are the closed list `ACTIONS` below, each a fixed
command with the unit's own name as its only variable, checked against
`_UNIT_NAME` first — never a shell, never a name built from what a log or a
file says. It is the code that decides what may run; the AI engine that
explains a failed unit on `/boot-check/` is never consulted here and never
could be — this script reads no AI answer, no log, nothing but `systemctl`'s
own two fixed reads.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REQUEST_GLOB = "request-*.json"
REQUEST_PREFIX = "request-"
RESULT_PREFIX = "result-"
COMMAND_TIMEOUT = 30
# A request this old has already made the web side time out and move on;
# acting on it now would restart a unit with nobody watching for why.
STALE_AFTER = timedelta(minutes=2)
# Request/result pairs kept this long, so the directory never grows
# unbounded (the same "bounded by age" principle as `boot_checks.history`).
PRUNE_AFTER = timedelta(days=1)

# A systemd unit name, with its type suffix — the only shape this script
# ever runs a command against.
_UNIT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@:-]{0,180}\.(service|socket|timer|mount|path|target)$")

# Every action the catalogue may take, and the fixed command it runs; the
# unit's own name, once validated, is the only part filled in. One entry
# today — more are added here, never by a value the web side alone chooses.
ACTIONS: dict[str, tuple[str, ...]] = {
    "restart_unit": ("systemctl", "restart", "{unit}"),
}
# The one read this script trusts to say what is actually failed, run again
# both before and after acting — never the request's own claim.
FAILED_UNITS = ("systemctl", "--failed", "--no-legend", "--plain", "--no-pager")


def _run(command: tuple[str, ...]) -> str:
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=COMMAND_TIMEOUT, check=False)

    if result.returncode != 0:
        stderr = (result.stderr or result.stdout or "").strip().splitlines()
        raise OSError(stderr[-1] if stderr else f"{command[0]} failed")

    return result.stdout


def currently_failed(text: str) -> set[str]:
    return {line.split()[0] for line in text.splitlines() if line.strip()}


def _outcome(status: str, detail: str = "") -> dict[str, object]:
    return {"status": status, "detail": detail[:400], "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def handle(payload: object) -> dict[str, object]:
    """
    One request, start to finish: the action and the unit it names, revalidated
    against a fresh read of what is actually failed, acted on only then, and the
    outcome always said — refused, errored, or done. Calls `_run` by its module
    name throughout (never binds it as a default), so a test replaces it the same
    way `aistack-boot-facts`'s own tests do: `monkeypatch.setattr(unit, "_run", ...)`.
    """

    if not isinstance(payload, dict):
        return _outcome("error", "unreadable request")

    action = payload.get("action")
    unit = payload.get("unit")

    if action not in ACTIONS:
        return _outcome("refused", f"action not in the catalogue: {action!r}")

    if not isinstance(unit, str) or not _UNIT_NAME.match(unit):
        return _outcome("refused", "not a unit name")

    try:
        failed_before = currently_failed(_run(FAILED_UNITS))
    except (OSError, subprocess.TimeoutExpired) as error:
        return _outcome("error", f"could not read the failed units: {error}")

    if unit not in failed_before:
        return _outcome("refused", "no longer reported as failed")

    command = tuple(part.replace("{unit}", unit) for part in ACTIONS[action])

    try:
        _run(command)
    except (OSError, subprocess.TimeoutExpired) as error:
        return _outcome("error", str(error))

    try:
        failed_after = currently_failed(_run(FAILED_UNITS))
    except (OSError, subprocess.TimeoutExpired) as error:
        return _outcome("ok", f"redémarré ; nouvel état non relu : {error}")

    if unit in failed_after:
        return _outcome("error", "still failed after restarting")

    return _outcome("ok")


def _write(path: Path, payload: dict[str, object]) -> None:
    """Same atomic replace as `aistack-boot-facts`: a reader never sees a half-written file."""

    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")
        temporary = Path(handle.name)

    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def _result_path(request_path: Path) -> Path:
    return request_path.with_name(RESULT_PREFIX + request_path.name[len(REQUEST_PREFIX) :])


def process(requests_dir: Path, now: datetime) -> int:
    """
    Every request not yet answered, oldest first; one already stale is dropped
    without acting. Request/result pairs older than `PRUNE_AFTER` are removed first,
    so the directory stays bounded. Returns how many requests were answered.
    """

    for path in requests_dir.glob("*.json"):
        try:
            age = now - datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        except OSError:
            continue

        if age > PRUNE_AFTER:
            try:
                path.unlink()
            except OSError:
                pass

    handled = 0

    for request_path in sorted(requests_dir.glob(REQUEST_GLOB)):
        result_path = _result_path(request_path)

        if result_path.exists():
            continue

        try:
            age = now - datetime.fromtimestamp(request_path.stat().st_mtime, timezone.utc)
        except OSError:
            continue

        if age > STALE_AFTER:
            continue

        try:
            payload = json.loads(request_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = None

        _write(result_path, handle(payload))
        handled += 1

    return handled


def main() -> int:
    parser = argparse.ArgumentParser(description="Act on the one entry of the actions catalogue a request file asks for, revalidated fresh before anything runs.")
    parser.add_argument("--requests", required=True, type=Path)
    arguments = parser.parse_args()

    arguments.requests.mkdir(parents=True, exist_ok=True)
    process(arguments.requests, datetime.now(timezone.utc))

    return 0


if __name__ == "__main__":
    sys.exit(main())
