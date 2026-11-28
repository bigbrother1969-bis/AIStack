"""
`evaluate_linux_services_gap` — the Services-Linux-domain analogue of
`evaluate_inventory_gap`/`evaluate_uncovered_state` (LS3b,
`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`). Every
`RuntimeFinding` built here is also checked against the catalogs by
`tests/unit/runtime/conftest.py`'s autouse fixture — the English
catalog must render each finding's `message` to exactly its own
`interpretation`/`remediation` text.
"""

from __future__ import annotations

from aistack.contracts.linux_service_anomaly import (
    ACTIVE_WITHOUT_CONFIG,
    INSTALLED_BUT_INACTIVE,
    UNIT_FAILED,
    LinuxServiceAnomaly,
)
from aistack.contracts.runtime_finding import CitedReading
from aistack.contracts.undeclared import UNDECLARED
from aistack.runtime.evaluate_linux_services_gap import (
    DEPLOYMENT_MISCONFIGURATION,
    ENERGY_INEFFICIENCY,
    LINUX_SERVICES_GAP_SOURCE,
    LINUX_SERVICES_GAP_QUALIFICATIONS,
    SUSTAINABILITY_ANOMALY,
    TECHNICAL_DEBT,
    evaluate_linux_services_gap,
)

HOST = "192.168.1.40"
SERVICE = "mariadb"


def anomaly(
    kind: str = UNIT_FAILED, *, service: str = SERVICE, host: str = HOST, detail: str = ""
) -> LinuxServiceAnomaly:
    return LinuxServiceAnomaly(kind=kind, host=host, service=service, detail=detail)


def test_no_anomalies_yields_no_findings():
    assert evaluate_linux_services_gap([]) == ()


def test_a_finding_is_qualified_with_all_four_terms():
    findings = evaluate_linux_services_gap([anomaly()])

    assert len(findings) == 1
    assert findings[0].qualifications == LINUX_SERVICES_GAP_QUALIFICATIONS
    assert findings[0].qualifications == (
        TECHNICAL_DEBT,
        DEPLOYMENT_MISCONFIGURATION,
        ENERGY_INEFFICIENCY,
        SUSTAINABILITY_ANOMALY,
    )


def test_the_finding_subject_names_the_service_and_its_host():
    findings = evaluate_linux_services_gap([anomaly(service="postgresql", host="192.168.1.41")])

    assert findings[0].subject == "postgresql (192.168.1.41)"


def test_the_finding_cites_ops_0004_as_its_signature():
    findings = evaluate_linux_services_gap([anomaly()])

    assert findings[0].signature == "OPS-0004"


def test_the_confidence_reflects_a_measured_reading():
    findings = evaluate_linux_services_gap([anomaly()])

    assert findings[0].confidence == "Measured"


def test_the_finding_starts_ungrounded_like_any_other():
    findings = evaluate_linux_services_gap([anomaly()])

    assert findings[0].grounding == UNDECLARED


def test_the_evidence_cites_the_anomaly_finder_and_the_anomaly_itself():
    gap = anomaly()
    findings = evaluate_linux_services_gap([gap])

    evidence = findings[0].evidence
    assert len(evidence) == 1
    assert isinstance(evidence[0], CitedReading)
    assert evidence[0].provider == LINUX_SERVICES_GAP_SOURCE
    assert evidence[0].reading == gap


def test_a_failed_unit_names_the_service_and_host_and_the_unit_itself():
    findings = evaluate_linux_services_gap([anomaly(UNIT_FAILED)])

    assert SERVICE in findings[0].interpretation
    assert HOST in findings[0].interpretation
    assert "systemd unit" in findings[0].interpretation
    assert "systemctl" in findings[0].remediation


def test_installed_but_inactive_has_its_own_sentence():
    findings = evaluate_linux_services_gap([anomaly(INSTALLED_BUT_INACTIVE)])

    assert "inactive" in findings[0].interpretation
    assert "start it" in findings[0].remediation


def test_active_without_config_has_its_own_sentence():
    findings = evaluate_linux_services_gap([anomaly(ACTIVE_WITHOUT_CONFIG)])

    assert "no known configuration file" in findings[0].interpretation
    assert "configuration actually lives" in findings[0].remediation


def test_one_finding_per_anomaly_several_hosts_and_services():
    findings = evaluate_linux_services_gap(
        [
            anomaly(service="a", host="192.168.1.40"),
            anomaly(service="b", host="192.168.1.41"),
        ]
    )

    assert {f.subject for f in findings} == {"a (192.168.1.40)", "b (192.168.1.41)"}
    assert all(f.qualifications == LINUX_SERVICES_GAP_QUALIFICATIONS for f in findings)
