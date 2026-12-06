"""Where the decisions are kept: `finding-decisions.json`, and a journal beside it.

Written only by the screens that take a decision, never by the vigil, so a click
during a pass is never overwritten by it (the same arrangement as `arrivals-decisions.json`).
A file that cannot be read counts as no decision: a page never fails because of it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from aistack.decisions.decision import KINDS, Decision

FILE = "finding-decisions.json"
JOURNAL = "finding-decisions.jsonl"


def _entry(decision: Decision) -> dict[str, Any]:
    return {
        "ref": decision.ref,
        "kind": decision.kind,
        "rank": decision.rank,
        "by": decision.by,
        "at": decision.at.isoformat(),
        "until": decision.until.isoformat(),
        "reason": decision.reason,
    }


def _decision(raw: object) -> Decision | None:
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return None

    try:
        return Decision(
            ref=str(raw["ref"]),
            kind=str(raw["kind"]),
            rank=int(raw["rank"]),
            by=str(raw.get("by", "")),
            at=datetime.fromisoformat(str(raw["at"])),
            until=datetime.fromisoformat(str(raw["until"])),
            reason=str(raw.get("reason", "")),
        )
    except (KeyError, TypeError, ValueError):
        return None


def read(directory: Path) -> dict[str, Decision]:
    """The decisions in force, by `ref`; `{}` when there is no file or it cannot be read, a bad entry is skipped."""

    try:
        data = json.loads((directory / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    raw = data.get("decisions") if isinstance(data, dict) else None
    found = [_decision(item) for item in raw] if isinstance(raw, list) else []

    return {decision.ref: decision for decision in found if decision is not None}


def write(directory: Path, decisions: Mapping[str, Decision]) -> None:
    path = directory / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    body = {"decisions": [_entry(decisions[ref]) for ref in sorted(decisions)]}
    temporary.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)


def _journal(directory: Path, action: str, entry: dict[str, Any], now: datetime) -> None:
    line = {"at": now.isoformat(), "action": action, **entry}
    directory.mkdir(parents=True, exist_ok=True)

    with (directory / JOURNAL).open("a", encoding="utf-8") as journal:
        journal.write(json.dumps(line, ensure_ascii=False) + "\n")


def record(directory: Path, decision: Decision) -> None:
    """Keep the decision (replacing an earlier one on the same finding) and journal it."""

    decisions = read(directory)
    decisions[decision.ref] = decision
    write(directory, decisions)
    _journal(directory, "decide", _entry(decision), decision.at)


def withdraw(directory: Path, ref: str, by: str, now: datetime) -> bool:
    """Take the decision back, so the finding is shown again; False when there was none."""

    decisions = read(directory)

    if ref not in decisions:
        return False

    del decisions[ref]
    write(directory, decisions)
    _journal(directory, "withdraw", {"ref": ref, "by": by}, now)
    return True
