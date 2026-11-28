from __future__ import annotations

from dataclasses import dataclass

# The two directions of a mismatch, same vocabulary as `InventoryGap`
# (Docker), a different contract: both `host` and `service` are always
# known here, on either side, since LS2's catalog already carries both
# for a discovered pair, and LS3d's declaration always names both too —
# unlike a Docker container, whose declared name is only known from the
# declaration itself.
DISCOVERED_UNDECLARED = "discovered_undeclared"
DECLARED_UNDISCOVERED = "declared_undiscovered"
KINDS = (DISCOVERED_UNDECLARED, DECLARED_UNDISCOVERED)


@dataclass(frozen=True)
class LinuxServiceInventoryGap:
    """
    One mismatch between the declared Linux services inventory
    (`linux_services_inventory.yml`, LS3d) and the last
    `linux_services.discover` catalog (LS2).

    `DISCOVERED_UNDECLARED`: a (host, service) pair the catalog reports
    that no declaration names. `DECLARED_UNDISCOVERED`: a declared
    (host, service) pair not found in the last catalog.

    A gap is never written back by itself: the owner edits
    `linux_services_inventory.yml` by hand.
    """

    kind: str
    host: str
    service: str

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("LinuxServiceInventoryGap requires a kind")

        if self.kind not in KINDS:
            raise ValueError(
                f"LinuxServiceInventoryGap.kind must be one of {KINDS}, not "
                f"{self.kind!r}"
            )

        if not self.host.strip():
            raise ValueError("LinuxServiceInventoryGap requires a non-blank host")

        if not self.service.strip():
            raise ValueError("LinuxServiceInventoryGap requires a non-blank service")
