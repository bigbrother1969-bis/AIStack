from __future__ import annotations

from dataclasses import dataclass

# LS3a's three retained heuristics (CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md).
UNIT_FAILED = "unit_failed"
INSTALLED_BUT_INACTIVE = "installed_but_inactive"
ACTIVE_WITHOUT_CONFIG = "active_without_config"
KINDS = (UNIT_FAILED, INSTALLED_BUT_INACTIVE, ACTIVE_WITHOUT_CONFIG)


@dataclass(frozen=True)
class LinuxServiceAnomaly:
    """
    One internal inconsistency found in a single host/service pair's own
    observation (LS1/LS2, `ADR-0035`) — never a comparison against a
    declared inventory: none exists yet for these services (unlike
    Docker's `service_categorization.yml`), a gap this cadrage names
    explicitly and defers to a later, separate lot (LS3d).

    `UNIT_FAILED`: systemd itself reports the unit as `failed`.
    `INSTALLED_BUT_INACTIVE`: the package is installed (`package_version`
    non-empty) but the unit is `inactive`.
    `ACTIVE_WITHOUT_CONFIG`: the unit is `active` but no known
    configuration file was found.

    Deliberately not retained: "active without a listening port" — a
    service bound to a unix socket only (PHP-FPM, often) is not an
    error, per `LinuxServicesDiscoveryProvider`'s own docstring; treating
    it as one would be a guaranteed false positive.

    This is not yet a `RuntimeFinding` (no `OPS-0004` qualifications, no
    citation, no i18n) — that full governed pipeline, the size of its
    own lot once measured against Docker's `inventory_gap` precedent, is
    deferred to LS3b.
    """

    kind: str
    host: str
    service: str
    detail: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"LinuxServiceAnomaly.kind must be one of {KINDS}, not {self.kind!r}")

        if not self.host.strip():
            raise ValueError("a Linux service anomaly names the host it was observed on; this one names none")

        if not self.service.strip():
            raise ValueError("a Linux service anomaly names the service it was observed on; this one names none")
