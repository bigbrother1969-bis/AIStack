from dataclasses import asdict

from aistack.catalog.linux_services import LinuxServicesCatalogBuilder
from aistack.contracts.linux_service_declaration import LinuxServiceDeclaration
from aistack.contracts.linux_service_inventory_gap import (
    DECLARED_UNDISCOVERED,
    DISCOVERED_UNDECLARED,
)
from aistack.kernel.catalog import catalog_from_dict
from aistack.runtime.linux_service_inventory_gap import (
    discovered_linux_services,
    find_linux_service_inventory_gaps,
)


def test_a_declared_and_discovered_pair_is_not_flagged():
    gaps = find_linux_service_inventory_gaps(
        [LinuxServiceDeclaration(service="mariadb", host="192.168.1.40")],
        discovered=frozenset({("192.168.1.40", "mariadb")}),
    )

    assert gaps == ()


def test_a_discovered_pair_not_declared_anywhere_is_flagged():
    gaps = find_linux_service_inventory_gaps(
        [],
        discovered=frozenset({("192.168.1.40", "mariadb")}),
    )

    assert len(gaps) == 1
    assert gaps[0].kind == DISCOVERED_UNDECLARED
    assert gaps[0].host == "192.168.1.40"
    assert gaps[0].service == "mariadb"


def test_a_declared_pair_never_discovered_is_flagged():
    gaps = find_linux_service_inventory_gaps(
        [LinuxServiceDeclaration(service="mariadb", host="192.168.1.40")],
        discovered=frozenset(),
    )

    assert len(gaps) == 1
    assert gaps[0].kind == DECLARED_UNDISCOVERED
    assert gaps[0].host == "192.168.1.40"
    assert gaps[0].service == "mariadb"


def test_the_same_service_on_two_hosts_is_tracked_independently():
    gaps = find_linux_service_inventory_gaps(
        [LinuxServiceDeclaration(service="mariadb", host="192.168.1.40")],
        discovered=frozenset({("192.168.1.41", "mariadb")}),
    )

    kinds = {(gap.kind, gap.host, gap.service) for gap in gaps}
    assert kinds == {
        (DECLARED_UNDISCOVERED, "192.168.1.40", "mariadb"),
        (DISCOVERED_UNDECLARED, "192.168.1.41", "mariadb"),
    }


def test_both_directions_in_the_same_batch():
    gaps = find_linux_service_inventory_gaps(
        [
            LinuxServiceDeclaration(service="mariadb", host="192.168.1.40"),
            LinuxServiceDeclaration(service="apache", host="192.168.1.41"),
        ],
        discovered=frozenset(
            {("192.168.1.40", "mariadb"), ("192.168.1.42", "php")}
        ),
    )

    kinds = {(gap.kind, gap.host, gap.service) for gap in gaps}
    assert kinds == {
        (DECLARED_UNDISCOVERED, "192.168.1.41", "apache"),
        (DISCOVERED_UNDECLARED, "192.168.1.42", "php"),
    }


def test_an_empty_declaration_and_empty_discovery_flags_nothing():
    assert find_linux_service_inventory_gaps([], discovered=frozenset()) == ()


def test_gaps_are_sorted_by_host_then_service_within_each_direction():
    gaps = find_linux_service_inventory_gaps(
        [],
        discovered=frozenset(
            {("192.168.1.41", "zeta"), ("192.168.1.40", "alpha"), ("192.168.1.40", "beta")}
        ),
    )

    assert [(gap.host, gap.service) for gap in gaps] == [
        ("192.168.1.40", "alpha"),
        ("192.168.1.40", "beta"),
        ("192.168.1.41", "zeta"),
    ]


def test_an_on_demand_service_stopped_is_not_a_gap_and_running_is_still_declared():
    frigate = LinuxServiceDeclaration(service="frigate", host="192.168.1.40", on_demand=True)

    assert find_linux_service_inventory_gaps([frigate], discovered=frozenset()) == ()
    assert (
        find_linux_service_inventory_gaps(
            [frigate], discovered=frozenset({("192.168.1.40", "frigate")})
        )
        == ()
    )


def observation(*hosts: dict) -> dict:
    return {
        "provider": {"id": "aistack.provider.linux_services"},
        "collected_at": "2026-11-28T12:00:00+00:00",
        "linux_services": {"cidr": "192.168.1.0/24", "hosts": list(hosts)},
    }


def host(host: str, *services: dict, ssh_username: str = "pi") -> dict:
    return {"host": host, "ssh_username": ssh_username, "services": list(services)}


def service(name: str, *, unit_state: str = "active") -> dict:
    return {
        "service": name,
        "unit_state": unit_state,
        "listening_ports": [],
        "config_path": "/etc/example.conf",
        "package_version": "1.0",
        "observed_at": "2026-11-28T12:00:00+00:00",
    }


def test_discovered_linux_services_reads_host_and_service_from_the_catalog():
    catalog = LinuxServicesCatalogBuilder().build(
        observation(
            host("192.168.1.40", service("mariadb"), service("apache")),
            host("192.168.1.41", service("postgresql")),
        )
    )

    assert discovered_linux_services(catalog) == frozenset(
        {
            ("192.168.1.40", "mariadb"),
            ("192.168.1.40", "apache"),
            ("192.168.1.41", "postgresql"),
        }
    )


def test_discovered_linux_services_round_trips_through_catalog_from_dict():
    """The same catalog, read back from its own `asdict`/JSON shape, as
    the health domain actually reads it from disk."""

    catalog = catalog_from_dict(
        asdict(
            LinuxServicesCatalogBuilder().build(
                observation(host("192.168.1.40", service("mariadb")))
            )
        )
    )

    assert discovered_linux_services(catalog) == frozenset({("192.168.1.40", "mariadb")})
