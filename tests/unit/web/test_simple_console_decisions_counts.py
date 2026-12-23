"""
Les décisions sur les constats, au-delà de la console simplifiée (ADR-0037, M2) : ce que la
pastille Sécurité, la pastille Dépannage et le bandeau des contrôles du matin comptent quand un
constat est mis de côté, et l'heure de la page « Mis de côté ». Les pages de détail, elles,
listent toujours tout : mis de côté n'est jamais caché.
"""

from __future__ import annotations

import html
import json
import re
import socket
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from aistack.boot_checks.screen import Indicator
from aistack.decisions import decision as rules
from aistack.decisions import store
from aistack.i18n import Language, Languages
from aistack.web.app import create_app
from aistack.web.decided import (
    decided_indicator,
    hidden_cockpit_keys,
    hidden_security_keys,
)
from aistack.web.exposure import Listeners
from aistack.web.simple_decisions import WARNING_RANK
from tests.conftest import use_source
from tests.unit.web_signed_in import signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))
# Taken from the real clock: the page lists what is still set aside today, so a fixed date made this test fail
# as soon as the decision lapsed (it did, on 2026-12-13).
NOW = datetime.now(timezone.utc).replace(second=0, microsecond=0)


def client(generated: Path) -> TestClient:
    return TestClient(
        create_app(generated, LISTENERS, LANGUAGES),
        base_url="http://testserver:8186",
        follow_redirects=False,
    )


def security(generated: Path, findings: dict[str, str]) -> None:
    (generated / "security-assessment.json").write_text(
        json.dumps({"security": {"findings": [{"key": k, "severity": s, "title": k} for k, s in findings.items()]}}),
        encoding="utf-8",
    )


def boot_check(generated: Path, status: str = "warning") -> None:
    now = datetime.now(timezone.utc).isoformat()
    (generated / "boot-check.json").write_text(
        json.dumps(
            {
                "overall": status,
                "anomalies": 1,
                "checked_at": now,
                "booted_at": now,
                "results": [{"control": "memory_pressure", "status": status, "summary": "swap used at 62%", "details": []}],
            }
        ),
        encoding="utf-8",
    )


def put_aside(generated: Path, ref: str, rank: int, days: int = 7) -> None:
    store.record(generated, rules.snooze(ref, rank, days, "tester", datetime.now(timezone.utc)))


def badge(web: TestClient, card: str) -> dict[str, object] | None:
    found = web.get("/pending").json()
    return found.get(card)


def test_the_security_badge_does_not_count_what_is_set_aside(generated: Path):
    security(generated, {"exposure.port": "fix", "images.old": "watch"})
    web = signed_in(client(generated))
    assert badge(web, "/security/")["count"] == 2  # type: ignore[index]

    put_aside(generated, "security:exposure.port", rank=2)
    shown = badge(web, "/security/")

    assert shown is not None
    assert shown["count"] == 1
    assert shown["level"] == "watch"


def test_the_security_badge_is_gone_when_everything_is_set_aside(generated: Path):
    security(generated, {"exposure.port": "fix"})
    web = signed_in(client(generated))

    put_aside(generated, "security:exposure.port", rank=2)

    assert badge(web, "/security/") is None


def test_a_finding_that_got_worse_is_counted_again(generated: Path):
    security(generated, {"exposure.port": "watch"})
    put_aside(generated, "security:exposure.port", rank=1)
    web = signed_in(client(generated))
    assert badge(web, "/security/") is None

    security(generated, {"exposure.port": "fix"})

    assert badge(web, "/security/")["count"] == 1  # type: ignore[index]


def test_the_gauge_and_the_badge_agree(generated: Path):
    security(generated, {"exposure.port": "fix", "images.old": "watch"})
    put_aside(generated, "security:exposure.port", rank=2)
    web = signed_in(client(generated))

    assert "1 constat(s) à traiter" in web.get("/simple").text
    assert badge(web, "/security/")["count"] == 1  # type: ignore[index]


def test_the_troubleshooting_badge_does_not_count_a_storage_finding_set_aside(
    generated: Path, monkeypatch: pytest.MonkeyPatch
):
    host = socket.gethostname()
    mount = generated / "volume"
    mount.mkdir()
    thresholds = generated / "storage_thresholds.yml"
    thresholds.write_text(
        f"""
hosts:
  - host: {host}
    thresholds:
      - mount: {mount}
        kind: free_bytes
        free_gb: 999999999
""",
        encoding="utf-8",
    )
    use_source(monkeypatch, "storage_thresholds", thresholds)
    web = signed_in(client(generated))
    page = web.get("/simple").text
    found = re.search(r'name="ref" value="(cockpit:[^"]+)"', page)
    assert found is not None
    ref = html.unescape(found.group(1))
    key = ref.removeprefix("cockpit:")
    (generated / "health-state.json").write_text(
        json.dumps(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "score": 90,
                "debt": 0,
                "findings": [
                    {"key": key, "domain": "x", "subject": "s", "text": "t", "message": []},
                    {"key": "other::s::k", "domain": "y", "subject": "s", "text": "t", "message": []},
                ],
            }
        ),
        encoding="utf-8",
    )
    assert badge(web, "/troubleshooting/")["count"] == 2  # type: ignore[index]

    put_aside(generated, ref, rank=WARNING_RANK)

    assert badge(web, "/troubleshooting/")["count"] == 1  # type: ignore[index]


def test_nothing_is_hidden_without_a_decision(generated: Path):
    now = datetime.now(timezone.utc)

    assert hidden_security_keys(generated, now) == frozenset()
    assert hidden_cockpit_keys(generated, ["a::b::c"], now) == frozenset()


def test_the_start_up_strip_counts_what_is_left(generated: Path):
    boot_check(generated, "warning")
    web = signed_in(client(generated))
    assert web.get("/boot-state").json()["pills"][0]["level"] == "watch"

    put_aside(generated, f"boot_checks:{socket.gethostname()}:memory_pressure", rank=1)

    assert web.get("/boot-state").json()["pills"][0]["level"] == "clean"


def test_the_indicator_keeps_an_unknown_verdict_unknown(generated: Path):
    put_aside(generated, f"boot_checks:{socket.gethostname()}:memory_pressure", rank=1)
    unknown = Indicator("unknown", 0, None, "no verdict yet")

    assert decided_indicator(generated, unknown, datetime.now(timezone.utc)) == unknown


def test_the_set_aside_page_gives_the_time_of_the_house(generated: Path):
    security(generated, {"exposure.port": "fix"})
    decision = rules.snooze("security:exposure.port", 2, 7, "tester", NOW)
    store.record(generated, decision)
    until = decision.until.astimezone(ZoneInfo("Europe/Paris"))

    page = signed_in(client(generated)).get("/simple/set-aside/").text

    # Not the UTC reading of the same instant (an hour apart in winter, two in summer).
    assert until.strftime("%d/%m/%Y à %H:%M") in page
