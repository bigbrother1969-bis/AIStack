"""
The access page's form, read back into choices (`ADR-0038`, B3).

The page lists every entry of the table with one box per profile an
administrator can tick, named `box__<id>__<profile>`. A box that is not in the
form is not ticked. What the form says is cut down to what the code allows
(a disabled box is never sent, and a forged one counts for nothing), and only
what differs from the default AIStack ships is kept: the file holds the
owner's choices, nothing else.
"""

from __future__ import annotations

from collections.abc import Mapping

from aistack.access.model import TICKABLE, Table, allowed_by

BOX = "box__"


def box_name(entry_id: str, profile: str) -> str:
    return f"{BOX}{entry_id}__{profile}"


def choices_from_form(table: Table, fields: Mapping[str, str]) -> dict[str, frozenset[str]]:
    """The owner's choices after this form: for each entry, what was ticked, kept only when it is not the default."""

    choices: dict[str, frozenset[str]] = {}

    for row in table.rows:
        entry = row.entry
        ticked = frozenset(profile for profile in TICKABLE if box_name(entry.id, profile) in fields)
        ticked &= allowed_by(entry.lowest)

        if ticked != entry.default:
            choices[entry.id] = ticked

    return choices


def describe_changes(table: Table, choices: Mapping[str, frozenset[str]]) -> list[str]:
    """What these choices change in who reaches what, one short phrase per entry: `service:jellyfin +user -advanced`."""

    found: list[str] = []

    for row in table.rows:
        entry = row.entry
        new = frozenset(choices.get(entry.id, entry.default)) & allowed_by(entry.lowest)

        if new == row.effective:
            continue

        moves = [f"+{profile}" for profile in TICKABLE if profile in new - row.effective]
        moves += [f"-{profile}" for profile in TICKABLE if profile in row.effective - new]
        found.append(f"{entry.id} {' '.join(moves)}")

    return found
