"""
`aistack.runtime.linux_services_gap.find_linux_services_anomalies` (LS3a,
`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`). Three internal-
consistency heuristics over LS2's own catalog — never a comparison against
a declared inventory, unlike Docker's `find_inventory_gaps`: no such
inventory exists yet for these services.
"""

from __future__ import annotations

from aistack.catalog.linux_services import LinuxServicesCatalogBuilder
from aistack.contracts.linux_service_anomaly import (
    ACTIVE_WITHOUT_CONFIG,
    INSTALLED_BUT_INACTIVE,
    UNIT_FAILED,
)
from aistack.runtime.linux_services_gap import find_linux_services_anomalies


def observation(*hosts: dict) -> dict:
    return {
        "provider": {"id": "aistack.provider.linux_services"},
        "collected_at": "2026-11-28T12:00:00+00:00",
        "linux_services": {"cidr": "192.168.1.0/24", "hosts": list(hosts)},
    }


def host(host: str, *services: dict, ssh_username: str = "pi") -> dict:
    return {"host": host, "ssh_username": ssh_username, "services": list(services)}


def service(
    name: str,
    *,
    unit_state: str = "active",
    listening_ports: list[int] | None = None,
    package_version: str | None = "1.0",
    config_path: str | None = "/etc/example.conf",
    observed_at: str = "2026-11-28T12:00:00+00:00",
) -> dict:
    entry = {
        "service": name,
        "unit_state": unit_state,
        "listening_ports": listening_ports or [],
        "config_path": config_path,
        "observed_at": observed_at,
    }
    if package_version is not None:
        entry["package_version"] = package_version
    return entry


def catalog_of(*hosts: dict):
    return LinuxServicesCatalogBuilder().build(observation(*hosts))


def test_a_consistent_catalog_has_no_anomaly():
    catalog = catalog_of(
        host("192.168.1.40", service("mariadb", unit_state="active", config_path="/etc/x.cnf"))
    )

    assert find_linux_services_anomalies(catalog) == ()


def test_a_failed_unit_is_an_anomaly_whatever_else_is_true():
    catalog = catalog_of(
        host("192.168.1.40", service("mariadb", unit_state="failed", package_version=None, config_path=None))
    )

    anomalies = find_linux_services_anomalies(catalog)

    assert len(anomalies) == 1
    assert anomalies[0].kind == UNIT_FAILED
    assert anomalies[0].host == "192.168.1.40"
    assert anomalies[0].service == "mariadb"


def test_installed_but_inactive_is_an_anomaly():
    catalog = catalog_of(
        host("192.168.1.40", service("postgresql", unit_state="inactive", package_version="1:15.4"))
    )

    anomalies = find_linux_services_anomalies(catalog)

    assert len(anomalies) == 1
    assert anomalies[0].kind == INSTALLED_BUT_INACTIVE


def test_not_installed_and_inactive_is_not_an_anomaly():
    """Never installed in the first place: inactive is the normal state,
    not a gap to surface."""

    catalog = catalog_of(
        host("192.168.1.40", service("postgresql", unit_state="inactive", package_version=None))
    )

    assert find_linux_services_anomalies(catalog) == ()


def test_active_without_config_is_an_anomaly():
    catalog = catalog_of(host("192.168.1.40", service("apache", unit_state="active", config_path=None)))

    anomalies = find_linux_services_anomalies(catalog)

    assert len(anomalies) == 1
    assert anomalies[0].kind == ACTIVE_WITHOUT_CONFIG


def test_active_without_a_listening_port_is_never_an_anomaly():
    """Deliberately not retained (cadrage, grounded in LS1's own
    docstring): PHP-FPM, often bound to a unix socket only, would
    otherwise be a guaranteed false positive."""

    catalog = catalog_of(
        host(
            "192.168.1.40",
            service("php", unit_state="active", listening_ports=[], config_path="/etc/php/8.2/fpm/php.ini"),
        )
    )

    assert find_linux_services_anomalies(catalog) == ()


def test_several_hosts_and_services_are_sorted_by_host_then_service():
    catalog = catalog_of(
        host("192.168.1.41", service("postgresql", unit_state="failed")),
        host("192.168.1.40", service("apache", unit_state="failed"), service("mariadb", unit_state="failed")),
    )

    anomalies = find_linux_services_anomalies(catalog)

    assert [(a.host, a.service) for a in anomalies] == [
        ("192.168.1.40", "apache"),
        ("192.168.1.40", "mariadb"),
        ("192.168.1.41", "postgresql"),
    ]


def test_an_empty_catalog_has_no_anomaly():
    assert find_linux_services_anomalies(catalog_of()) == ()
