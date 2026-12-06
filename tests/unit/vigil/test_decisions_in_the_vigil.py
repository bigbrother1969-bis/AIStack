"""
Les décisions sur les constats dans la vigie (ADR-0037) : ce qui est mis de côté n'est ni dit tout de suite,
ni redit dans le résumé du jour ou du matin, et revient dans les messages quand il revient dans les comptes.
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timezone
from pathlib import Path

from aistack.boot_checks.state import read_verdict
from aistack.decisions import decision as rules
from aistack.decisions import store
from aistack.i18n import translator_for
from aistack.security.definition import SecurityDefinition
from aistack.vigil import boot_notify, notify, security_notify
from aistack.vigil.snapshot import Snapshot, SnapshotFinding
from aistack.web.decided import hidden_boot_controls

NOW = datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)
KEY = "exposure.port"
REAL = translator_for("fr")


def T(key: str, **params: object) -> str:
    """The real translator; a key the catalog does not have (a control invented for the test) says itself."""

    try:
        return REAL(key, **params)
    except KeyError:
        return key


def report(severity: str) -> dict[str, object]:
    return {
        "collected_at": NOW.isoformat(),
        "findings": [{"key": KEY, "severity": severity, "title": "port ouvert", "evidence": []}],
    }


def tell(severity: str, hidden: frozenset[str] = frozenset(), previous: notify.State | None = None) -> security_notify.Outcome:
    known = previous or notify.State(known=True, security_known=True)

    return security_notify.events(T, known, report(severity), None, None, NOW, SecurityDefinition(), hidden)


def test_a_finding_to_fix_is_told_at_once_unless_it_is_set_aside():
    assert [event.kind for event in tell("fix").events] == ["security"]
    assert tell("fix").told == (KEY,)

    outcome = tell("fix", frozenset({KEY}))

    assert outcome.events == []
    assert outcome.told == ()


def test_a_finding_that_comes_back_from_being_set_aside_is_told_again():
    hidden = tell("fix", frozenset({KEY}))
    previous = notify.State(known=True, security_known=True, security_told=hidden.told)

    assert [event.kind for event in tell("fix", previous=previous).events] == ["security"]


def test_a_finding_to_watch_is_left_out_of_the_day_message_but_keeps_its_age():
    assert tell("watch").events != []

    outcome = tell("watch", frozenset({KEY}))

    assert outcome.events == []
    assert KEY in outcome.watch_since


def snapshot(*findings: SnapshotFinding, score: int = 80) -> Snapshot:
    return Snapshot(NOW.isoformat(), score, 0, tuple(findings))


def test_a_silent_host_set_aside_is_not_told_but_stays_recorded():
    silent = SnapshotFinding("Hôtes::pi::silent", "Hôtes", "pi", "ne répond plus")
    previous = notify.State(known=True, score=80)

    told, current = notify.events(T, previous, snapshot(silent), [], (), frozenset({silent.key}))
    plain, _ = notify.events(T, previous, snapshot(silent), [], ())

    assert [event.kind for event in plain] == ["host"]
    assert told == []
    assert current.findings == (silent.key,)


def test_a_finding_set_aside_is_not_listed_under_a_health_drop():
    other = SnapshotFinding("Stockage::disque::bas", "Stockage", "disque", "peu de place")
    previous = notify.State(known=True, score=90)

    told, _ = notify.events(T, previous, snapshot(other, score=80), [], (), frozenset({other.key}))

    assert [event.kind for event in told] == ["health"]
    assert not any(event.line.startswith("· ") for event in told)


def boot_check(generated: Path) -> None:
    now = datetime.now(timezone.utc).isoformat()
    (generated / "boot-check.json").write_text(
        json.dumps(
            {
                "overall": "warning",
                "anomalies": 1,
                "checked_at": now,
                "booted_at": now,
                "results": [{"control": "memory_pressure", "status": "warning", "summary": "swap used at 62%", "details": []}],
            }
        ),
        encoding="utf-8",
    )


def test_the_morning_summary_leaves_out_the_controls_set_aside(tmp_path: Path):
    boot_check(tmp_path)
    verdict = read_verdict(tmp_path)

    assert len(boot_notify._details(T, verdict)) == 1
    assert boot_notify._details(T, verdict, frozenset({"memory_pressure"})) == []


def test_the_controls_set_aside_are_those_of_this_machine_only(tmp_path: Path):
    boot_check(tmp_path)
    now = datetime.now(timezone.utc)
    assert hidden_boot_controls(tmp_path, now) == frozenset()

    store.record(tmp_path, rules.snooze(f"boot_checks:{socket.gethostname()}:memory_pressure", 1, 7, "tester", now))
    store.record(tmp_path, rules.snooze("boot_checks:another-host:memory_pressure", 1, 7, "tester", now))

    assert hidden_boot_controls(tmp_path, now) == frozenset({"memory_pressure"})
