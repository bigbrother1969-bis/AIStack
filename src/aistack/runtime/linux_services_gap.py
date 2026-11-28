from __future__ import annotations

from aistack.contracts.linux_service_anomaly import (
    ACTIVE_WITHOUT_CONFIG,
    INSTALLED_BUT_INACTIVE,
    UNIT_FAILED,
    LinuxServiceAnomaly,
)
from aistack.kernel.catalog import Catalog


def find_linux_services_anomalies(catalog: Catalog) -> tuple[LinuxServiceAnomaly, ...]:
    """
    Three internal-consistency heuristics over the Linux Services
    Runtime Catalog (LS2, `catalog_id="linux-services-runtime"`), none
    of them a comparison against a declared inventory — see
    `LinuxServiceAnomaly`'s own docstring and
    `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`.

    Sorted by host then service, for a deterministic report.
    """

    anomalies: list[LinuxServiceAnomaly] = []

    for item in sorted(
        catalog.items,
        key=lambda item: (item.metadata.get("host", ""), item.metadata.get("service", "")),
    ):
        host = item.metadata.get("host", "")
        service = item.metadata.get("service", "")
        unit_state = item.metadata.get("unit_state", "")
        package_version = item.metadata.get("package_version", "")
        config_path = item.metadata.get("config_path", "")

        if unit_state == "failed":
            anomalies.append(LinuxServiceAnomaly(UNIT_FAILED, host, service, "unit_state=failed"))

        if package_version and unit_state == "inactive":
            anomalies.append(
                LinuxServiceAnomaly(
                    INSTALLED_BUT_INACTIVE, host, service, f"package_version={package_version}"
                )
            )

        if unit_state == "active" and not config_path:
            anomalies.append(LinuxServiceAnomaly(ACTIVE_WITHOUT_CONFIG, host, service, "config_path="))

    return tuple(anomalies)
