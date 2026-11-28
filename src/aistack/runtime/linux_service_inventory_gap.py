from __future__ import annotations

from collections.abc import Sequence

from aistack.contracts.linux_service_declaration import LinuxServiceDeclaration
from aistack.contracts.linux_service_inventory_gap import (
    DECLARED_UNDISCOVERED,
    DISCOVERED_UNDECLARED,
    LinuxServiceInventoryGap,
)
from aistack.kernel.catalog import Catalog


def find_linux_service_inventory_gaps(
    declared: Sequence[LinuxServiceDeclaration],
    discovered: frozenset[tuple[str, str]],
) -> tuple[LinuxServiceInventoryGap, ...]:
    """
    Compare the (host, service) pairs declared in
    `linux_services_inventory.yml` (LS3d) with the ones the last
    `linux_services.discover` catalog (LS2) reports.

    Returns DISCOVERED_UNDECLARED gaps, then DECLARED_UNDISCOVERED gaps,
    each sorted by (host, service). A service declared `on_demand` is
    never reported as undiscovered, since being absent is its normal
    state.
    """

    declared_pairs: dict[tuple[str, str], LinuxServiceDeclaration] = {
        (item.host, item.service): item for item in declared
    }
    on_demand = {
        (item.host, item.service) for item in declared if item.on_demand
    }

    gaps: list[LinuxServiceInventoryGap] = []

    for host, service in sorted(discovered):
        if (host, service) not in declared_pairs:
            gaps.append(
                LinuxServiceInventoryGap(
                    kind=DISCOVERED_UNDECLARED, host=host, service=service
                )
            )

    for host, service in sorted(declared_pairs):
        if (host, service) not in discovered and (host, service) not in on_demand:
            gaps.append(
                LinuxServiceInventoryGap(
                    kind=DECLARED_UNDISCOVERED, host=host, service=service
                )
            )

    return tuple(gaps)


def discovered_linux_services(catalog: Catalog) -> frozenset[tuple[str, str]]:
    """
    Every (host, service) pair the Linux Services Runtime Catalog (LS2)
    reports, from its items' own `host`/`service` metadata
    (`LinuxServicesCatalogBuilder`).
    """

    return frozenset(
        (item.metadata["host"], item.metadata["service"])
        for item in catalog.items
        if item.kind == "linux_service"
    )
