"""
The channel caps the profile (`ADR-0038` § 7).

Who a person is comes from the identity provider; where they come from is the port their request reached. The two
meet in one place, `current_profile` (`aistack.web.authentication`), which every guard already asks: the identity gives
the profile, the channel can lower it and never raise it. An administrator administers from the local network,
Tailscale or WireGuard; on the public address they are an advanced person: they read, and act on nothing.

A pure function: nothing here reads a request or a file.
"""

from __future__ import annotations

from aistack.access.model import ADMIN, ADVANCED


def capped(profile: str | None, on_lan: bool) -> str | None:
    """The profile a request is served with: `admin` needs the local network, anywhere else it is `advanced`."""

    if profile == ADMIN and not on_lan:
        return ADVANCED

    return profile
