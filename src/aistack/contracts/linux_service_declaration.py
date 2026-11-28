from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LinuxServiceDeclaration:
    """
    One Linux service the owner expects to find running on a given host,
    loaded from `linux_services_inventory.yml` (LS3d).

    Unlike `service_categorization.yml`'s services, a Linux service is
    always host-scoped: the same service name (`mariadb`) can be declared
    on several hosts independently, and `host` is what identifies which
    declaration a discovered (host, service) pair matches. An `on_demand`
    service is started only when needed, so its absence from the last
    discovery is never reported as a gap.
    """

    service: str
    host: str
    on_demand: bool = False
