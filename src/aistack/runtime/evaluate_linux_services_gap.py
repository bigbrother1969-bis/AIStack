"""
Turn `LinuxServiceAnomaly`s (internal inconsistencies in the Linux
Services Runtime Catalog, LS3a) into `RuntimeFinding`s carrying all four
`OPS-0004` qualifications — the LS3b half of
`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`. Never a
comparison to a declared inventory, unlike `evaluate_inventory_gap`:
none exists yet for these services (LS3d, not engaged).
"""

from __future__ import annotations

from collections.abc import Sequence

from aistack.contracts.finding_message import FindingMessage, part
from aistack.contracts.linux_service_anomaly import (
    ACTIVE_WITHOUT_CONFIG,
    INSTALLED_BUT_INACTIVE,
    UNIT_FAILED,
    LinuxServiceAnomaly,
)
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding
from aistack.contracts.undeclared import UNDECLARED

# `OPS-0004` vocabulary; `RuntimeFinding.QUALIFICATIONS` holds the full list.
TECHNICAL_DEBT = "OPS-0004/technical-debt"
DEPLOYMENT_MISCONFIGURATION = "OPS-0004/deployment-misconfiguration"
ENERGY_INEFFICIENCY = "OPS-0004/energy-inefficiency"
SUSTAINABILITY_ANOMALY = "OPS-0004/sustainability-anomaly"

LINUX_SERVICES_GAP_QUALIFICATIONS = (
    TECHNICAL_DEBT,
    DEPLOYMENT_MISCONFIGURATION,
    ENERGY_INEFFICIENCY,
    SUSTAINABILITY_ANOMALY,
)

# An anomaly comes from a pure function over LS2's own catalog, not from a
# live provider, so that function itself is cited as the source.
LINUX_SERVICES_GAP_SOURCE = "aistack.runtime.linux_services_gap.find_linux_services_anomalies"

SIGNATURE = "OPS-0004"


def evaluate_linux_services_gap(
    anomalies: Sequence[LinuxServiceAnomaly],
) -> tuple[RuntimeFinding, ...]:
    """One `RuntimeFinding` per anomaly, citing all four `OPS-0004` qualifications."""

    return tuple(
        RuntimeFinding(
            subject=f"{anomaly.service} ({anomaly.host})",
            signature=SIGNATURE,
            interpretation=_interpretation(anomaly),
            remediation=_remediation(anomaly),
            message=_message(anomaly),
            confidence="Measured",
            grounding=UNDECLARED,
            evidence=(CitedReading(provider=LINUX_SERVICES_GAP_SOURCE, reading=anomaly),),
            qualifications=LINUX_SERVICES_GAP_QUALIFICATIONS,
        )
        for anomaly in anomalies
    )


def _interpretation(anomaly: LinuxServiceAnomaly) -> str:
    service, host = anomaly.service, anomaly.host

    if anomaly.kind == UNIT_FAILED:
        return (
            f"{service} on {host} is reported failed by its own systemd unit — "
            f"an internal inconsistency LS3a's own heuristics name, not a "
            f"comparison to any declared inventory."
        )
    if anomaly.kind == INSTALLED_BUT_INACTIVE:
        return (
            f"{service} is installed on {host} but its systemd unit is "
            f"inactive — an internal inconsistency LS3a's own heuristics "
            f"name, not a comparison to any declared inventory."
        )
    assert anomaly.kind == ACTIVE_WITHOUT_CONFIG  # KINDS has no fourth member.
    return (
        f"{service} is active on {host} but no known configuration file "
        f"was found for it — an internal inconsistency LS3a's own "
        f"heuristics name, not a comparison to any declared inventory."
    )


def _remediation(anomaly: LinuxServiceAnomaly) -> str:
    service, host = anomaly.service, anomaly.host

    if anomaly.kind == UNIT_FAILED:
        return (
            f"Check {service}'s status and logs on {host} (systemctl "
            f"status, journalctl -u) and restart or fix it — this stays "
            f"reported as long as the unit remains failed."
        )
    if anomaly.kind == INSTALLED_BUT_INACTIVE:
        return (
            f"Confirm whether {service} should be running on {host} — "
            f"start it if it should be, or uninstall it if it no longer "
            f"has a reason to stay."
        )
    assert anomaly.kind == ACTIVE_WITHOUT_CONFIG  # KINDS has no fourth member.
    return (
        f"Confirm where {service}'s configuration actually lives on "
        f"{host} — LS1's declared path may not match this installation, "
        f"or it may use a non-standard layout."
    )


def _message(anomaly: LinuxServiceAnomaly) -> FindingMessage:
    """The same sentences as `_interpretation`/`_remediation`, as catalog keys."""

    service, host = anomaly.service, anomaly.host

    return FindingMessage(
        interpretation=(
            part(
                f"findings.linux_services_gap.{anomaly.kind}.interpretation",
                service=service,
                host=host,
            ),
        ),
        remediation=(
            part(
                f"findings.linux_services_gap.{anomaly.kind}.remediation",
                service=service,
                host=host,
            ),
        ),
    )
