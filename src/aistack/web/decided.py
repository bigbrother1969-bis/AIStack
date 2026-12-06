"""The counts, once the decisions are applied (ADR-0037, M2).

`aistack.web.simple_decisions` says which findings a person put aside. The
pastilles of the console, the start-up strip and the card of the health
findings count findings too: they ask here what is left to count, so that what
was put aside is not counted twice over, in the simplified console and out of it.

Only the counts follow the decisions. The detail pages (`/security/`,
`/boot-check/`, `/troubleshooting/`) keep listing every finding: put aside is
never hidden.
"""

from __future__ import annotations

import socket
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from aistack.boot_checks.controls import PENDING
from aistack.boot_checks.definition import CRITICAL, WARNING
from aistack.boot_checks.screen import Indicator
from aistack.boot_checks.state import read_verdict
from aistack.decisions import decision as rules
from aistack.decisions import store
from aistack.web.simple_decisions import (
    BACKUPS,
    CRITICAL_RANK,
    WARNING_RANK,
    boot_entries,
    security_entries,
    set_aside_refs,
    shown_entries,
)

SECURITY_PREFIX = "security:"
COCKPIT_PREFIX = "cockpit:"
OK = "ok"


def hidden_security_keys(generated_dir: Path, now: datetime) -> frozenset[str]:
    """The keys of the security findings set aside: the card of the console does not count them."""

    decisions = store.read(generated_dir)

    if not decisions:
        return frozenset()

    refs = set_aside_refs(security_entries(generated_dir, now), decisions, now)

    return frozenset(ref.removeprefix(SECURITY_PREFIX) for ref in refs)


def hidden_cockpit_keys(generated_dir: Path, keys: Iterable[str], now: datetime) -> frozenset[str]:
    """Of these keys of the health cockpit (`domain::subject::kind`), the ones set aside."""

    decisions = store.read(generated_dir)

    if not decisions:
        return frozenset()

    refs = {key: COCKPIT_PREFIX + key for key in keys}
    states = rules.states(((ref, WARNING_RANK) for ref in refs.values()), decisions, now)

    return frozenset(key for key, ref in refs.items() if states[ref] == rules.SET_ASIDE)


def decided_indicator(generated_dir: Path, shown: Indicator, now: datetime) -> Indicator:
    """This machine's start-up indicator without the controls set aside: the status and the count are those of what is left."""

    if shown.status == "unknown":
        return shown

    decisions = store.read(generated_dir)

    if not decisions:
        return shown

    entries = boot_entries(generated_dir, socket.gethostname())
    kept = shown_entries(entries, BACKUPS, decisions, now)

    if len(kept) == len(entries):
        return shown

    if kept:
        status = CRITICAL if any(entry.rank >= CRITICAL_RANK for entry in kept) else WARNING
    else:
        verdict = read_verdict(generated_dir)
        waiting = verdict is not None and any(item.status == PENDING for item in verdict.results)
        status = PENDING if waiting else OK

    return replace(shown, status=status, anomalies=len(kept))


def hidden_boot_controls(generated_dir: Path, now: datetime) -> frozenset[str]:
    """The start-up controls of this machine that are set aside: the morning summary does not tell them."""

    decisions = store.read(generated_dir)

    if not decisions:
        return frozenset()

    host = socket.gethostname()
    prefix = f"boot_checks:{host}:"
    refs = set_aside_refs(boot_entries(generated_dir, host), decisions, now)

    return frozenset(ref.removeprefix(prefix) for ref in refs if ref.startswith(prefix))
