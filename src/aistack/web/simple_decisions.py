"""What the simplified console knows of its findings, and what was decided about them (ADR-0037, M1).

The console shows four gauges; three of them stand on findings that a person can
understand and still not mean to act on. This module lists those findings the way the
decisions module wants them (a stable `ref`, a `rank` that only grows with the gravity,
whether the finding may be called wanted), and says which of them are shown. It reads
what the gauges already read and invents no measure of its own.

- Security: `security:<key>`, ranked as the assessment ranks them (information 0, watch 1,
  fix 2, urgent 3); an urgent finding cannot be accepted.
- Backups: `boot_checks:<host>:<control>` for each control of the morning checks in anomaly
  (warning 1, critical 2); a critical one cannot be accepted.
- Disk space: `storage:<subject>:<signature>`, one rank; any of them can be accepted.

"Updates" has none: its proposals are already governed in the dock (ADR-0019).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from aistack.boot_checks.controls import ANOMALIES
from aistack.boot_checks.definition import CRITICAL
from aistack.boot_checks.state import read_verdict
from aistack.contracts.runtime_finding import RuntimeFinding
from aistack.decisions import decision as rules
from aistack.decisions.decision import Decision
from aistack.health.domains import storage_domain
from aistack.security import screen as security_screen
from aistack.security import series as security_series
from aistack.security import window as security_window
from aistack.security.findings import FIX, SEVERITIES, URGENT
from aistack.vigil.notify import read_state

# The same words as `aistack.web.simple_console`, which cannot be imported from here.
SECURITY, BACKUPS, STORAGE = "security", "backups", "storage"

URGENT_RANK = SEVERITIES.index(URGENT)
FIX_RANK = SEVERITIES.index(FIX)
CRITICAL_RANK = 2
WARNING_RANK = 1


@dataclass(frozen=True)
class Entry:
    """One finding of one gauge, as a decision sees it."""

    domain: str
    ref: str
    title: str
    rank: int
    acceptable: bool = True
    # Held back by a maintenance window (security only): not counted, as before.
    held: bool = False


def security_ref(key: str) -> str:
    return f"security:{key}"


def boot_ref(host: str, control: str) -> str:
    return f"boot_checks:{host}:{control}"


def storage_ref(domain: str, finding: RuntimeFinding) -> str:
    """`cockpit:<key>`: the key the vigil's snapshot gives the same finding (`domain::subject::kind`)."""

    from aistack.vigil.snapshot import finding_key

    parts = finding.message.interpretation if finding.message is not None else ()

    return "cockpit:" + finding_key(domain, finding.subject, parts[0].key if parts else finding.signature)


def security_entries(generated_dir: Path, now: datetime) -> list[Entry]:
    """The security findings to watch or worse, worst first (the order of `/security`)."""

    report = security_series.read_report(generated_dir)
    in_window = security_window.current(generated_dir, now) is not None
    watch_since = dict(read_state(generated_dir).watch_since)

    return [
        Entry(SECURITY, security_ref(row.key), row.title, SEVERITIES.index(row.severity), row.severity != URGENT, row.held)
        for row in security_screen.rows(report, in_window, watch_since)
    ]


def boot_entries(generated_dir: Path, host: str) -> list[Entry]:
    """The morning controls in anomaly, critical first."""

    verdict = read_verdict(generated_dir)

    if verdict is None:
        return []

    anomalous = [item for item in verdict.results if item.status in ANOMALIES]
    ordered = sorted(anomalous, key=lambda item: item.status != CRITICAL)

    return [
        Entry(
            BACKUPS,
            boot_ref(host, item.control),
            item.summary,
            CRITICAL_RANK if item.status == CRITICAL else WARNING_RANK,
            item.status != CRITICAL,
        )
        for item in ordered
    ]


def storage_entries(host: str) -> list[Entry]:
    domain = storage_domain(host)

    if not domain.instrumented:
        return []

    return [Entry(STORAGE, storage_ref(domain.name, found), found.interpretation, WARNING_RANK) for found in domain.findings]


def all_entries(generated_dir: Path, host: str, now: datetime) -> list[Entry]:
    return [*security_entries(generated_dir, now), *boot_entries(generated_dir, host), *storage_entries(host)]


def entry_states(entries: Iterable[Entry], decisions: Mapping[str, Decision], now: datetime) -> dict[str, str]:
    return rules.states(((entry.ref, entry.rank) for entry in entries), decisions, now)


def shown_entries(
    entries: Iterable[Entry],
    domain: str,
    decisions: Mapping[str, Decision],
    now: datetime,
) -> list[Entry]:
    """The findings of `domain` still shown: not held back, not set aside. Order kept (worst first)."""

    found = [entry for entry in entries if entry.domain == domain and not entry.held]
    states = entry_states(found, decisions, now)

    return [entry for entry in found if states[entry.ref] != rules.SET_ASIDE]


def set_aside_refs(entries: Iterable[Entry], decisions: Mapping[str, Decision], now: datetime) -> set[str]:
    return {ref for ref, state in entry_states(entries, decisions, now).items() if state == rules.SET_ASIDE}


def active(decisions: Mapping[str, Decision], now: datetime) -> list[Decision]:
    """What the "set aside" page lists: running decisions, and accepted ones (always, to be reviewed), soonest end first."""

    running = [d for d in decisions.values() if d.kind == rules.ACCEPT or now < d.until]

    return sorted(running, key=lambda d: d.until)
