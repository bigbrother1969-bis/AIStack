"""
Un port déclaré « voulu » (ADR-0037 § 7) : la page « Mis de côté » montre à l'administrateur la ligne
`declared_ports` à ajouter à `security.yml`, avec sa raison pour usage. Rien n'est écrit, et un
utilisateur ne la voit pas.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.i18n import Language, Languages
from aistack.web.app import create_app
from aistack.web.exposure import Listeners
from aistack.web.simple_console import _declared_line
from tests.unit.web_signed_in import as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))


def client(generated: Path) -> TestClient:
    return TestClient(
        create_app(generated, LISTENERS, LANGUAGES),
        base_url="http://testserver:8186",
        follow_redirects=False,
    )


def security(generated: Path, key: str) -> None:
    (generated / "security-assessment.json").write_text(
        json.dumps({"security": {"findings": [{"key": key, "severity": "watch", "title": "un port ouvert"}]}}),
        encoding="utf-8",
    )


def want(web: TestClient, key: str, reason: str = "relais TV") -> None:
    web.post("/simple/decide/security", data={"ref": f"security:{key}", "action": "accept", "reason": reason})


def aside(web: TestClient) -> str:
    return html.unescape(web.get("/simple/set-aside/").text)


@pytest.mark.parametrize(
    ("ref", "reason", "expected"),
    [
        ("security:exposure.sensitive.tcp.22", "SSH du portable", 'declared_ports:\n  22: "SSH du portable"'),
        ("security:exposure.critical.tcp.2375", "", 'declared_ports:\n  2375: "à préciser"'),
        ("security:exposure.undeclared_on_all_interfaces", "relais", 'declared_ports:\n  <port>: "relais"'),
        ("security:exposure.sensitive.tcp.22", 'dit "ssh"', 'declared_ports:\n  22: "dit \\"ssh\\""'),
        ("security:exposure.sensitive.tcp.abc", "x", ""),
        ("security:exposure.sensitive.icmp.22", "x", ""),
        ("security:hygiene.docker_socket", "x", ""),
        ("boot_checks:msi:memory_pressure", "x", ""),
    ],
)
def test_the_line_is_proposed_for_a_port_and_for_nothing_else(ref: str, reason: str, expected: str):
    assert _declared_line(ref, reason) == expected


def test_an_administrator_is_shown_the_line_of_a_wanted_port(generated: Path):
    security(generated, "exposure.sensitive.tcp.22")
    web = signed_in(client(generated))

    want(web, "exposure.sensitive.tcp.22", "SSH du portable")
    body = aside(web)

    assert "config/security.yml" in body
    assert 'declared_ports:\n  22: "SSH du portable"' in body


def test_nothing_is_written_by_showing_it(generated: Path):
    security(generated, "exposure.sensitive.tcp.22")
    web = signed_in(client(generated))
    before = sorted(path.name for path in generated.iterdir())

    want(web, "exposure.sensitive.tcp.22")
    aside(web)

    assert not list(generated.glob("security.yml"))
    assert "security.yml" not in " ".join(sorted(set(path.name for path in generated.iterdir()) - set(before)))


def test_a_user_does_not_see_the_line(generated: Path):
    security(generated, "exposure.sensitive.tcp.22")
    want(signed_in(client(generated)), "exposure.sensitive.tcp.22")

    assert "declared_ports" not in aside(as_user(client(generated)))


def test_a_finding_set_aside_for_a_while_has_no_line(generated: Path):
    security(generated, "exposure.sensitive.tcp.22")
    web = signed_in(client(generated))

    web.post("/simple/decide/security", data={"ref": "security:exposure.sensitive.tcp.22", "action": "snooze7"})

    assert "declared_ports" not in aside(web)
