"""
Les décisions sur les constats dans la console simplifiée (ADR-0037, M1) :
mettre de côté, « c'est fait », « c'est voulu », reprendre. Chaque test écrit la
trace réelle que la jauge lit, puis vérifie ce que la jauge et la page en disent.
"""

from __future__ import annotations

import html
import json
import re
import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.decisions import store
from aistack.i18n import Language, Languages
from aistack.web.app import create_app
from aistack.web.exposure import Listeners
from tests.conftest import use_source
from tests.unit.web_signed_in import as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))
PORT = "security:exposure.port"


def client(generated: Path) -> TestClient:
    return TestClient(
        create_app(generated, LISTENERS, LANGUAGES),
        base_url="http://testserver:8186",
        follow_redirects=False,
    )


def security(generated: Path, severity: str = "fix", key: str = "exposure.port") -> None:
    (generated / "security-assessment.json").write_text(
        json.dumps({"security": {"findings": [{"key": key, "severity": severity, "title": "port ouvert"}]}}),
        encoding="utf-8",
    )


def boot_check(generated: Path, status: str = "critical") -> None:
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


def decide(web: TestClient, domain: str, ref: str, action: str, reason: str = "") -> int:
    return web.post(f"/simple/decide/{domain}", data={"ref": ref, "action": action, "reason": reason}).status_code


def test_the_worst_security_finding_comes_with_its_buttons(generated: Path):
    security(generated)

    body = signed_in(client(generated)).get("/simple").text

    assert "port ouvert" in body
    for action in ("snooze1", "snooze7", "snooze30", "done", "accept"):
        assert f'value="{action}"' in body
    assert f'value="{PORT}"' in body


def test_a_user_is_not_offered_to_call_a_finding_wanted(generated: Path):
    security(generated)

    body = as_user(client(generated)).get("/simple").text

    assert 'value="snooze7"' in body
    assert 'value="done"' in body
    assert 'value="accept"' not in body
    assert "C'est voulu" not in body


def test_an_urgent_finding_cannot_be_called_wanted_not_even_offered(generated: Path):
    security(generated, "urgent")

    body = signed_in(client(generated)).get("/simple").text

    assert 'value="snooze7"' in body
    assert 'value="accept"' not in body


def test_nothing_is_offered_when_there_is_nothing_to_decide(generated: Path):
    body = signed_in(client(generated)).get("/simple").text

    assert 'value="snooze7"' not in body
    assert "Voir ce qui est mis de côté" not in body


def test_setting_a_finding_aside_takes_it_out_of_the_gauge(generated: Path):
    security(generated)
    web = signed_in(client(generated))

    assert decide(web, "security", PORT, "snooze7") == 303
    body = web.get("/simple").text

    assert "constat(s) à traiter" not in body
    assert "Protégée" in body
    assert "Tout est vert" in body
    assert "Voir ce qui est mis de côté (1)" in body
    assert store.read(generated)[PORT].kind == "snooze"


def test_a_finding_that_gets_worse_comes_back(generated: Path):
    security(generated, "watch")
    web = signed_in(client(generated))
    decide(web, "security", PORT, "snooze30")
    assert "constat(s) à traiter" not in web.get("/simple").text

    security(generated, "fix")
    body = web.get("/simple").text

    assert "constat(s) à traiter" in body
    assert 'value="snooze7"' in body


def test_one_set_aside_finding_leaves_the_others_counted(generated: Path):
    (generated / "security-assessment.json").write_text(
        json.dumps(
            {
                "security": {
                    "findings": [
                        {"key": "exposure.port", "severity": "fix", "title": "port ouvert"},
                        {"key": "images.old", "severity": "watch", "title": "image ancienne"},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    web = signed_in(client(generated))

    decide(web, "security", PORT, "snooze1")
    body = web.get("/simple").text

    assert "1 constat(s) à traiter" in body
    assert "image ancienne" in body
    assert "port ouvert" not in body


def test_done_hides_the_finding_for_now(generated: Path):
    security(generated)
    web = signed_in(client(generated))

    decide(web, "security", PORT, "done")

    assert "constat(s) à traiter" not in web.get("/simple").text
    assert store.read(generated)[PORT].kind == "done"


def test_an_administrator_calls_a_finding_wanted_with_a_reason(generated: Path):
    security(generated)
    web = signed_in(client(generated))

    assert decide(web, "security", PORT, "accept", "ouvert exprès pour le relais") == 303

    assert store.read(generated)[PORT].reason == "ouvert exprès pour le relais"
    assert "constat(s) à traiter" not in web.get("/simple").text


def test_wanted_without_a_reason_records_nothing(generated: Path):
    security(generated)
    web = signed_in(client(generated))

    assert decide(web, "security", PORT, "accept", "  ") == 303

    assert store.read(generated) == {}


def test_an_urgent_finding_posted_as_wanted_records_nothing(generated: Path):
    security(generated, "urgent")
    web = signed_in(client(generated))

    assert decide(web, "security", PORT, "accept", "non") == 303

    assert store.read(generated) == {}


def test_a_user_cannot_call_a_finding_wanted(generated: Path):
    security(generated)
    web = as_user(client(generated))

    assert decide(web, "security", PORT, "accept", "non") == 403

    assert store.read(generated) == {}


def test_a_user_can_set_a_finding_aside(generated: Path):
    security(generated)
    web = as_user(client(generated))

    assert decide(web, "security", PORT, "snooze7") == 303

    assert store.read(generated)[PORT].kind == "snooze"


@pytest.mark.parametrize(
    ("domain", "ref", "action"),
    [
        ("security", "security:nope", "snooze7"),  # not a finding of the gauge
        ("security", PORT, "forever"),  # not an action
        ("updates", PORT, "snooze7"),  # not a domain with decisions
        ("backups", PORT, "snooze7"),  # a finding of another domain
    ],
)
def test_what_the_browser_sends_is_checked(generated: Path, domain: str, ref: str, action: str):
    security(generated)
    web = signed_in(client(generated))

    assert decide(web, domain, ref, action) == 303

    assert store.read(generated) == {}


def test_a_start_up_check_in_anomaly_can_be_set_aside(generated: Path):
    boot_check(generated, "warning")
    web = signed_in(client(generated))
    assert "anomalie(s) à surveiller" in web.get("/simple").text
    ref = f"boot_checks:{socket.gethostname()}:memory_pressure"

    assert decide(web, "backups", ref, "snooze7") == 303
    body = web.get("/simple").text

    assert "anomalie(s) à surveiller" not in body
    assert "anomalie(s) à corriger" not in body


def test_a_critical_start_up_check_cannot_be_called_wanted(generated: Path):
    boot_check(generated, "critical")
    web = signed_in(client(generated))
    ref = f"boot_checks:{socket.gethostname()}:memory_pressure"

    assert decide(web, "backups", ref, "accept", "voulu") == 303

    assert store.read(generated) == {}
    assert decide(web, "backups", ref, "snooze1") == 303
    assert ref in store.read(generated)


def test_a_storage_shortage_can_be_set_aside(generated: Path, monkeypatch: pytest.MonkeyPatch):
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
    assert "volume(s) à surveiller" in page
    shown = re.search(r'name="ref" value="(cockpit:[^"]+)"', page)
    assert shown is not None

    assert decide(web, "storage", html.unescape(shown.group(1)), "snooze30") == 303
    body = web.get("/simple").text

    assert "volume(s) à surveiller" not in body
    assert "Suffisant" in body


def test_the_set_aside_page_lists_and_gives_back(generated: Path):
    security(generated)
    web = signed_in(client(generated))
    decide(web, "security", PORT, "snooze7")

    page = web.get("/simple/set-aside/")

    assert page.status_code == 200
    assert "port ouvert" in page.text
    assert "Mis de côté jusqu'au" in page.text
    assert web.get("/simple/set-aside").status_code == 200

    reply = web.post("/simple/withdraw", data={"ref": PORT})

    assert reply.status_code == 303
    assert store.read(generated) == {}
    assert "constat(s) à traiter" in web.get("/simple").text


def test_a_user_cannot_take_back_what_an_administrator_called_wanted(generated: Path):
    security(generated)
    decide(signed_in(client(generated)), "security", PORT, "accept", "voulu")

    assert as_user(client(generated)).post("/simple/withdraw", data={"ref": PORT}).status_code == 403
    assert PORT in store.read(generated)

    page = as_user(client(generated)).get("/simple/set-aside/").text
    assert "Voulu : voulu" in page
    assert "Reprendre" not in page


def test_a_bad_decisions_file_never_breaks_the_page(generated: Path):
    security(generated)
    (generated / store.FILE).write_text("{ not json", encoding="utf-8")

    reply = signed_in(client(generated)).get("/simple")

    assert reply.status_code == 200
    assert "constat(s) à traiter" in reply.text
