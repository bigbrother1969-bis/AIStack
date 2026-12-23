"""
The exposure page's form, read back into wishes (`ADR-0038` § 7, X4).

For each service the page shows a box `internet__<id>` (wanted on the Internet) and a choice `class__<id>`
(`none`, `own`: a sign-in of its own, `design`: public by design). What the form says is cut down to what the
ceiling allows: a service with no protection is never kept on the Internet, and a refused request is reported,
not silently dropped. The administration paths are not in the form: they come from the file as they are.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from aistack.access.exposure import (
    HOST_PREFIX,
    PROTECTION_DESIGN,
    PROTECTION_NONE,
    PROTECTION_OWN,
    Wishes,
)
from aistack.access.model import Entry

INTERNET = "internet__"
CLASS = "class__"
CLASSES = (PROTECTION_NONE, PROTECTION_OWN, PROTECTION_DESIGN)


def internet_name(entry_id: str) -> str:
    return f"{INTERNET}{entry_id}"


def class_name(entry_id: str) -> str:
    return f"{CLASS}{entry_id}"


def wishes_from_form(
    entries: Iterable[Entry], fields: Mapping[str, str], previous: Wishes
) -> tuple[Wishes, tuple[str, ...]]:
    """The wishes after this form, and the ids whose request for the Internet the ceiling refused."""

    listed = tuple(entries)
    internet: set[str] = set()
    own: set[str] = set()
    design: set[str] = set()
    refused: list[str] = []

    for entry in listed:
        chosen = fields.get(class_name(entry.id), PROTECTION_NONE)

        if chosen == PROTECTION_OWN:
            own.add(entry.id)
        elif chosen == PROTECTION_DESIGN:
            design.add(entry.id)

        if internet_name(entry.id) in fields:
            if chosen in (PROTECTION_OWN, PROTECTION_DESIGN):
                internet.add(entry.id)
            else:
                refused.append(entry.id)

    known = {entry.id for entry in listed}

    # A name of the tunnel that is not listed now (no snapshot, or a service carries it since) keeps what was said.
    for identifier in sorted(_unlisted_hosts(previous) - known):
        if previous.asked(identifier):
            internet.add(identifier)

        if identifier in previous.own_account:
            own.add(identifier)

        if identifier in previous.public_by_design:
            design.add(identifier)

    kept = {
        identifier: paths
        for identifier, paths in previous.admin_paths.items()
        if identifier in known or identifier.startswith(HOST_PREFIX)
    }

    return (
        Wishes(
            internet=frozenset(internet),
            own_account=frozenset(own),
            public_by_design=frozenset(design),
            admin_paths=kept,
        ),
        tuple(refused),
    )


def _unlisted_hosts(wishes: Wishes) -> set[str]:
    every = (
        set(wishes.internet) | set(wishes.own_account) | set(wishes.public_by_design)
    )

    return {identifier for identifier in every if identifier.startswith(HOST_PREFIX)}


def describe_changes(entries: Iterable[Entry], old: Wishes, new: Wishes) -> list[str]:
    """One short phrase per service whose wish changed: `service:jellyfin +internet class=own`."""

    found: list[str] = []

    for entry in entries:
        moves: list[str] = []

        if old.protection(entry.id) != new.protection(entry.id):
            moves.append(f"class={new.protection(entry.id)}")

        if old.asked(entry.id) != new.asked(entry.id):
            moves.append("+internet" if new.asked(entry.id) else "-internet")

        if moves:
            found.append(f"{entry.id} {' '.join(moves)}")

    return found
