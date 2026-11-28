"""
`evaluate_linux_service_inventory_gap` — the Linux-services-inventory
analogue of `evaluate_inventory_gap` (Docker), LS3d's own pair-based
contract (`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`).
Every `RuntimeFinding` built here is also checked against the catalogs
by `tests/unit/runtime/conftest.py`'s autouse fixture — the English
catalog must render each finding's `message` to exactly its own
`interpretation`/`remediation` text.
"""

from __future__ import annotations

from aistack.contracts.linux_service_inventory_gap import (
    DECLARED_UNDISCOVERED,
    DISCOVERED_UNDECLARED,
    LinuxServiceInventoryGap,
)
from aistack.contracts.runtime_finding import CitedReading
from aistack.contracts.undeclared import UNDECLARED
from aistack.runtime.evaluate_linux_service_inventory_gap import (
    DEPLOYMENT_MISCONFIGURATION,
    ENERGY_INEFFICIENCY,
    LINUX_SERVICE_INVENTORY_GAP_QUALIFICATIONS,
    LINUX_SERVICE_INVENTORY_GAP_SOURCE,
    SUSTAINABILITY_ANOMALY,
    TECHNICAL_DEBT,
    evaluate_linux_service_inventory_gap,
)

HOST = "192.168.1.40"
SERVICE = "mariadb"


def gap(kind: str = DISCOVERED_UNDECLARED, *, host: str = HOST, service: str = SERVICE) -> LinuxServiceInventoryGap:
    return LinuxServiceInventoryGap(kind=kind, host=host, service=service)


def test_no_gaps_yields_no_findings():
    assert evaluate_linux_service_inventory_gap([]) == ()


def test_a_finding_is_qualified_with_all_four_terms():
    findings = evaluate_linux_service_inventory_gap([gap()])

    assert len(findings) == 1
    assert findings[0].qualifications == LINUX_SERVICE_INVENTORY_GAP_QUALIFICATIONS
    assert findings[0].qualifications == (
        TECHNICAL_DEBT,
        DEPLOYMENT_MISCONFIGURATION,
        ENERGY_INEFFICIENCY,
        SUSTAINABILITY_ANOMALY,
    )


def test_the_finding_subject_names_the_service_and_its_host():
    findings = evaluate_linux_service_inventory_gap(
        [gap(service="postgresql", host="192.168.1.41")]
    )

    assert findings[0].subject == "postgresql (192.168.1.41)"


def test_the_finding_cites_ops_0004_as_its_signature():
    findings = evaluate_linux_service_inventory_gap([gap()])

    assert findings[0].signature == "OPS-0004"


def test_the_confidence_reflects_a_measured_reading():
    findings = evaluate_linux_service_inventory_gap([gap()])

    assert findings[0].confidence == "Measured"


def test_the_finding_starts_ungrounded_like_any_other():
    findings = evaluate_linux_service_inventory_gap([gap()])

    assert findings[0].grounding == UNDECLARED


def test_the_evidence_cites_the_gap_finder_and_the_gap_itself():
    one_gap = gap()
    findings = evaluate_linux_service_inventory_gap([one_gap])

    evidence = findings[0].evidence
    assert len(evidence) == 1
    assert isinstance(evidence[0], CitedReading)
    assert evidence[0].provider == LINUX_SERVICE_INVENTORY_GAP_SOURCE
    assert evidence[0].reading == one_gap


def test_a_discovered_undeclared_gap_names_the_declaration_file():
    findings = evaluate_linux_service_inventory_gap([gap(DISCOVERED_UNDECLARED)])

    assert SERVICE in findings[0].interpretation
    assert HOST in findings[0].interpretation
    assert "linux_services_inventory.yml" in findings[0].interpretation
    assert "linux_services_inventory.yml" in findings[0].remediation


def test_a_declared_undiscovered_gap_names_the_catalog():
    findings = evaluate_linux_service_inventory_gap([gap(DECLARED_UNDISCOVERED)])

    assert SERVICE in findings[0].interpretation
    assert HOST in findings[0].interpretation
    assert "linux_services.discover" in findings[0].interpretation
    assert "still exists" in findings[0].remediation


def test_one_finding_per_gap_several_hosts_and_services():
    findings = evaluate_linux_service_inventory_gap(
        [
            gap(service="a", host="192.168.1.40"),
            gap(service="b", host="192.168.1.41"),
        ]
    )

    assert {f.subject for f in findings} == {"a (192.168.1.40)", "b (192.168.1.41)"}
    assert all(
        f.qualifications == LINUX_SERVICE_INVENTORY_GAP_QUALIFICATIONS for f in findings
    )
