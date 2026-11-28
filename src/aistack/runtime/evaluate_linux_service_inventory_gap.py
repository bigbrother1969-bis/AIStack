"""
Turn `LinuxServiceInventoryGap`s (declared Linux services not found in
the last discovery, or discovered pairs not declared) into
`RuntimeFinding`s carrying all four `OPS-0004` qualifications — the
same shape as `evaluate_inventory_gap` (Docker), LS3d's own pair-based
contract instead of `InventoryGap`'s container-name one.
"""

from __future__ import annotations

from collections.abc import Sequence

from aistack.contracts.finding_message import FindingMessage, part
from aistack.contracts.linux_service_inventory_gap import (
    DISCOVERED_UNDECLARED,
    LinuxServiceInventoryGap,
)
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding
from aistack.contracts.undeclared import UNDECLARED

# `OPS-0004` vocabulary; `RuntimeFinding.QUALIFICATIONS` holds the full list.
TECHNICAL_DEBT = "OPS-0004/technical-debt"
DEPLOYMENT_MISCONFIGURATION = "OPS-0004/deployment-misconfiguration"
ENERGY_INEFFICIENCY = "OPS-0004/energy-inefficiency"
SUSTAINABILITY_ANOMALY = "OPS-0004/sustainability-anomaly"

LINUX_SERVICE_INVENTORY_GAP_QUALIFICATIONS = (
    TECHNICAL_DEBT,
    DEPLOYMENT_MISCONFIGURATION,
    ENERGY_INEFFICIENCY,
    SUSTAINABILITY_ANOMALY,
)

# A gap comes from a pure join, not from a provider, so the join function
# itself is cited as the source.
LINUX_SERVICE_INVENTORY_GAP_SOURCE = (
    "aistack.runtime.linux_service_inventory_gap.find_linux_service_inventory_gaps"
)

SIGNATURE = "OPS-0004"


def evaluate_linux_service_inventory_gap(
    gaps: Sequence[LinuxServiceInventoryGap],
) -> tuple[RuntimeFinding, ...]:
    """One `RuntimeFinding` per gap, citing all four `OPS-0004` qualifications."""

    return tuple(
        RuntimeFinding(
            subject=f"{gap.service} ({gap.host})",
            signature=SIGNATURE,
            interpretation=_interpretation(gap),
            remediation=_remediation(gap),
            message=_message(gap),
            confidence="Measured",
            grounding=UNDECLARED,
            evidence=(CitedReading(provider=LINUX_SERVICE_INVENTORY_GAP_SOURCE, reading=gap),),
            qualifications=LINUX_SERVICE_INVENTORY_GAP_QUALIFICATIONS,
        )
        for gap in gaps
    )


def _interpretation(gap: LinuxServiceInventoryGap) -> str:
    if gap.kind == DISCOVERED_UNDECLARED:
        return (
            f"{gap.service} is running on {gap.host} but "
            f"linux_services_inventory.yml declares no such service there — "
            f"the condition OPS-0004's seventh reference case names "
            f"(technical debt, deployment misconfiguration, energy "
            f"inefficiency, sustainability anomaly)."
        )

    return (
        f"{gap.service} is declared on {gap.host} in "
        f"linux_services_inventory.yml but was not found in the last "
        f"linux_services.discover catalog — the condition OPS-0004's "
        f"seventh reference case names (technical debt, deployment "
        f"misconfiguration, energy inefficiency, sustainability anomaly)."
    )


def _remediation(gap: LinuxServiceInventoryGap) -> str:
    if gap.kind == DISCOVERED_UNDECLARED:
        return (
            f"Confirm what {gap.service} on {gap.host} is, then either "
            f"declare it in linux_services_inventory.yml or remove it if "
            f"it should not be running — the gap this reference case "
            f"names, never assumed harmless."
        )

    return (
        f"Confirm whether {gap.service} still exists on {gap.host} — "
        f"restore it if it should be running, or remove its declaration "
        f"from linux_services_inventory.yml if it no longer applies."
    )


def _message(gap: LinuxServiceInventoryGap) -> FindingMessage:
    """The same two sentences as `_interpretation`/`_remediation`, as catalog keys."""

    if gap.kind == DISCOVERED_UNDECLARED:
        return FindingMessage(
            interpretation=(
                part(
                    "findings.linux_services_inventory_gap.undeclared.interpretation",
                    service=gap.service,
                    host=gap.host,
                ),
            ),
            remediation=(
                part(
                    "findings.linux_services_inventory_gap.undeclared.remediation",
                    service=gap.service,
                    host=gap.host,
                ),
            ),
        )

    return FindingMessage(
        interpretation=(
            part(
                "findings.linux_services_inventory_gap.missing.interpretation",
                service=gap.service,
                host=gap.host,
            ),
        ),
        remediation=(
            part(
                "findings.linux_services_inventory_gap.missing.remediation",
                service=gap.service,
                host=gap.host,
            ),
        ),
    )
