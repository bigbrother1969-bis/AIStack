"""
The history of actions executed from the catalogue (level 2 of the
autonomy axis, `CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`):
one line per restart an admin validated, shown next to the controls' own
state transitions (`boot_checks.history`) on the same `/boot-check/` page.

A second small journal, not a new field on `boot_checks.history.Event`: an
executed action is a different kind of fact — who validated it, what was
asked, what came back — from a control's own change of state, and the two
should stay easy to tell apart in the file as well as on the page. Bounded
by number of lines, the same "bounded by age/number" principle as the other
journal; best effort, so a journal that cannot be written never stops the
action itself from running.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ACTION_HISTORY = "boot-actions-history.jsonl"
MAX_LINES = 500


@dataclass(frozen=True)
class ActionEvent:
    at: str
    unit: str
    requested_by: str
    status: str
    detail: str = ""


def _file(host: str | None) -> str:
    from aistack.boot_checks.state import state_file

    if host is None:
        return ACTION_HISTORY

    state_file(host)  # refuses a name that is not a plain host name

    return f"boot-actions-history-{host}.jsonl"


def record_action(directory: Path, host: str | None, event: ActionEvent) -> None:
    """Append one action to the journal, oldest first, kept to `MAX_LINES`."""

    path = directory / _file(host)

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []

    lines.append(
        json.dumps(
            {"at": event.at, "unit": event.unit, "requested_by": event.requested_by, "status": event.status, "detail": event.detail}
        )
    )
    lines = lines[-MAX_LINES:]

    try:
        directory.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def read_action_history(directory: Path, host: str | None = None) -> tuple[ActionEvent, ...]:
    """The journal, oldest first; a line that cannot be read is skipped, a missing file is an empty history."""

    try:
        lines = (directory / _file(host)).read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()

    found = []

    for line in lines:
        try:
            raw = json.loads(line)
            found.append(
                ActionEvent(str(raw["at"]), str(raw["unit"]), str(raw.get("requested_by", "")), str(raw["status"]), str(raw.get("detail", "")))
            )
        except (ValueError, KeyError):
            continue

    return tuple(found)
