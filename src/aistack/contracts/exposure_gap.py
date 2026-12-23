"""
A service whose exposure to the Internet differs from what the owner wants (`ADR-0038` § 8); reported as a
Health finding by the Exposition domain.
"""

from __future__ import annotations

from dataclasses import dataclass

EXPOSED = "exposed"
NOT_OPEN = "not-open"
NOT_ALLOWED = "not-allowed"
ADMIN_OPEN = "admin-open"
GAPS = (EXPOSED, NOT_OPEN, NOT_ALLOWED, ADMIN_OPEN)


@dataclass(frozen=True)
class ExposureGap:
    """
    One difference between what the tunnel does and what the owner asked for.

    `service` is the id the exposure page uses (`service:<slug>` or `host:<name>`), `name` what a page shows,
    `host` the name the tunnel routes (empty when the address names none), `gap` one of `GAPS`, `measure` what
    the tunnel does with the name (`internet`, `private`, `absent`…) and `protection` the class the owner gave
    the service (`own`, `design` or `none`). `paths` names the administration paths that answer from the
    Internet, for `admin-open` only.
    """

    service: str
    name: str
    gap: str
    measure: str
    protection: str
    host: str = ""
    paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.service.strip():
            raise ValueError("an exposure gap names no service")

        if not self.name.strip():
            raise ValueError(f"{self.service}: an exposure gap shows no name")

        if self.gap not in GAPS:
            raise ValueError(
                f"{self.service}: {self.gap!r} is not an exposure gap; expected one of {GAPS}"
            )

        if self.gap == ADMIN_OPEN and not self.paths:
            raise ValueError(
                f"{self.service}: an open administration path names no path"
            )
