"""
What a homepage offers, made from the access table (`ADR-0038`, B4).

Three homepages share one layout: the light one (anonymous and user), the advanced one and the administrator's.
What differs is what the table lets each profile reach. A homepage only gives access: it carries no gauge, no finding,
no state of any machine, so what it shows cannot leak anything about the house. Pure functions: nothing here reads a
file or a request.
"""

from __future__ import annotations

from collections.abc import Iterable

from aistack.access.catalogue import DIAGNOSTIC
from aistack.access.model import ADMIN, ADVANCED, SCREEN, SERVICE, Entry, Row, Table

LIGHT = "light"
ADVANCED_HOME = "advanced"
ADMIN_HOME = "admin"


def variant_of(profile: str | None) -> str:
    """The homepage a profile gets: administrators the full one, `advanced` the diagnostic one, anyone else the light one."""

    if profile == ADMIN:
        return ADMIN_HOME

    if profile == ADVANCED:
        return ADVANCED_HOME

    return LIGHT


def href_of(entry: Entry) -> str:
    """Where a screen's card leads: its page, or its router's root."""

    if entry.path:
        return entry.path

    return f"{entry.prefix}/" if entry.prefix else "/"


def screens_for(
    table: Table, profile: str | None, lan_only: frozenset[str], on_lan: bool
) -> tuple[tuple[Row, ...], int]:
    """
    The screens a profile reaches that can be opened from where it stands, and how many were left out.

    A screen served on the local network only leads nowhere from the public address: its card is not offered there,
    and the page says some are left out.
    """

    shown: list[Row] = []
    left_out = 0

    for row in table.visible_to(profile, SCREEN):
        if row.entry.prefix in lan_only and not on_lan:
            left_out += 1
            continue

        shown.append(row)

    return tuple(shown), left_out


def services_for(table: Table, profile: str | None) -> tuple[Row, ...]:
    """The services of the house ticked for a profile (an administrator sees them all)."""

    return table.visible_to(profile, SERVICE)


def diagnostic_screens(
    table: Table, profile: str | None, lan_only: frozenset[str], on_lan: bool
) -> tuple[Row, ...]:
    """The read-and-diagnose screens a profile reaches that can be opened from where it stands."""

    shown, _ = screens_for(table, profile, lan_only, on_lan)

    return tuple(row for row in shown if row.entry.category == DIAGNOSTIC)


def by_category(rows: Iterable[Row]) -> tuple[tuple[str, tuple[Row, ...]], ...]:
    """Rows by category, in the order each first appears; the unclassified ones last."""

    order: list[str] = []
    found: dict[str, list[Row]] = {}

    for row in rows:
        category = row.entry.category

        if category not in found:
            order.append(category)
            found[category] = []

        found[category].append(row)

    order.sort(key=lambda category: category == "")

    return tuple((category, tuple(found[category])) for category in order)
