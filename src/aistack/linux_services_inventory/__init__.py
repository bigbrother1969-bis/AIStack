"""
Linux services inventory (LS3d): for each Linux service the owner expects
to find running, hors Docker, the host it is declared on.

Declared, not observed: `linux_services_inventory.yml` lists the services
the owner has confirmed, each tied to a host; the health cockpit compares
it with the last `linux_services.discover` catalog (LS2) to find gaps,
the same way `service_categorization.yml` does for Docker containers
(`aistack.runtime.inventory_gap`) — but for services never reported as
internal anomalies (`aistack.runtime.linux_services_gap`, LS3a/LS3b),
which never compare to a declaration.
"""

from aistack.linux_services_inventory.yaml import load_linux_services_inventory_yaml

__all__ = ["load_linux_services_inventory_yaml"]
