import pytest

from aistack.contracts.linux_service_inventory_gap import (
    DECLARED_UNDISCOVERED,
    DISCOVERED_UNDECLARED,
    LinuxServiceInventoryGap,
)


def test_a_discovered_undeclared_gap_is_accepted():
    gap = LinuxServiceInventoryGap(
        kind=DISCOVERED_UNDECLARED, host="192.168.1.40", service="mariadb"
    )

    assert gap.host == "192.168.1.40"
    assert gap.service == "mariadb"


def test_a_declared_undiscovered_gap_is_accepted():
    gap = LinuxServiceInventoryGap(
        kind=DECLARED_UNDISCOVERED, host="192.168.1.41", service="postgresql"
    )

    assert gap.kind == DECLARED_UNDISCOVERED


def test_an_unknown_kind_is_refused():
    with pytest.raises(ValueError, match="must be one of"):
        LinuxServiceInventoryGap(kind="mystery-kind", host="h", service="s")


def test_a_blank_kind_is_refused():
    with pytest.raises(ValueError, match="requires a kind"):
        LinuxServiceInventoryGap(kind="", host="h", service="s")


def test_a_blank_host_is_refused():
    with pytest.raises(ValueError, match="non-blank host"):
        LinuxServiceInventoryGap(kind=DISCOVERED_UNDECLARED, host="", service="s")


def test_a_blank_service_is_refused():
    with pytest.raises(ValueError, match="non-blank service"):
        LinuxServiceInventoryGap(kind=DISCOVERED_UNDECLARED, host="h", service="")
