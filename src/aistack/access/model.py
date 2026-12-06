"""
Who sees what (`ADR-0038`): the access table.

The table lists every screen of AIStack and every service of the house, and
says for each which profiles reach it. Three things make it up:

- the **catalogue** (`aistack.access.catalogue`): the screens of AIStack, each
  with the lowest profile the code allows it to be opened to (`lowest`) and
  the audience it ships with (`default`). The code fixes `lowest`; nobody can
  open a screen beyond it, whatever the owner's file says;
- the **services** of the house, one per target of `cmdb_probe_targets.yml`
  (their name, address and, optionally, the owner's own category);
- the **owner's choices** (`aistack.access.overrides`): for an entry, the
  profiles an administrator ticked, which replace the default.

An administrator reaches everything: that column is never ticked, never
asked. The effective audience of an entry is what was ticked, cut down to
what `lowest` allows. Nothing here reads a file or a request: pure functions.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from aistack.architecture.cmdb_definition import CmdbProbeTargetDefinition

ANONYMOUS = "anonymous"
USER = "user"
ADVANCED = "advanced"
ADMIN = "admin"

# From the most closed to the most open: nobody (no session) first, then the profiles a person can have.
RANK = {ANONYMOUS: 0, USER: 1, ADVANCED: 2, ADMIN: 3}
# What an administrator can tick; the administrator's own column is fixed.
TICKABLE = (ANONYMOUS, USER, ADVANCED)

SCREEN = "screen"
SERVICE = "service"
KINDS = (SCREEN, SERVICE)

SERVICE_PREFIX = "service:"


def allowed_by(lowest: str) -> frozenset[str]:
    """The profiles an entry may be opened to, given the lowest profile the code allows."""

    return frozenset(profile for profile in TICKABLE if RANK[profile] >= RANK[lowest])


@dataclass(frozen=True)
class Entry:
    """
    One screen of AIStack or one service of the house.

    `prefix` is the router prefix of a screen (`/security`); `path` the page of
    a screen that has no router of its own (`/health.html`); `name` and `url`
    belong to a service. `category` groups entries on the settings page: the
    owner's own word for a service, a code for a screen; empty when none.
    """

    id: str
    kind: str
    lowest: str
    default: frozenset[str] = frozenset()
    category: str = ""
    prefix: str = ""
    path: str = ""
    name: str = ""
    url: str = ""

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("an access entry has no id")

        if self.kind not in KINDS:
            raise ValueError(f"{self.id}: unknown kind {self.kind!r}")

        if self.lowest not in RANK:
            raise ValueError(f"{self.id}: unknown lowest profile {self.lowest!r}")

        beyond = self.default - allowed_by(self.lowest)

        if beyond:
            raise ValueError(
                f"{self.id}: shipped open to {', '.join(sorted(beyond))}, below its lowest profile {self.lowest}"
            )


@dataclass(frozen=True)
class Row:
    """An entry with what was ticked for it and what that comes to once the code's limit is applied."""

    entry: Entry
    audience: frozenset[str]
    effective: frozenset[str]

    @property
    def clamped(self) -> bool:
        """Whether the limit the code fixes removed something that was ticked."""

        return self.audience != self.effective


@dataclass(frozen=True)
class Table:
    rows: tuple[Row, ...]
    # Entries of the owner's file that the table no longer knows (a service taken away): ignored, said.
    unknown: tuple[str, ...] = ()

    def row(self, entry_id: str) -> Row | None:
        for row in self.rows:
            if row.entry.id == entry_id:
                return row

        return None

    def allows(self, entry_id: str, profile: str | None) -> bool:
        """
        Whether `profile` reaches the entry. `None` (revoked) and a profile nobody knows reach nothing;
        an administrator reaches everything, even what the table does not know; an entry unknown to the
        table is closed to everyone else.
        """

        if profile is None or profile not in RANK:
            return False

        if profile == ADMIN:
            return True

        row = self.row(entry_id)

        return row is not None and profile in row.effective

    def visible_to(self, profile: str | None, kind: str | None = None) -> tuple[Row, ...]:
        """The rows `profile` reaches, in the table's order, of one `kind` when asked."""

        return tuple(
            row
            for row in self.rows
            if (kind is None or row.entry.kind == kind) and self.allows(row.entry.id, profile)
        )

    def grouped(self, kind: str) -> tuple[tuple[str, tuple[Row, ...]], ...]:
        """The rows of one kind by category, in the order each category first appears."""

        order: list[str] = []
        found: dict[str, list[Row]] = {}

        for row in self.rows:
            if row.entry.kind != kind:
                continue

            if row.entry.category not in found:
                order.append(row.entry.category)
                found[row.entry.category] = []

            found[row.entry.category].append(row)

        return tuple((category, tuple(found[category])) for category in order)


def slug(name: str) -> str:
    """A name as an id: no accent, lower case, letters and digits joined by one hyphen."""

    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()

    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def service_entries(targets: Iterable[CmdbProbeTargetDefinition]) -> tuple[Entry, ...]:
    """One entry per target of `cmdb_probe_targets.yml`. Closed to everyone but administrators until one ticks it."""

    taken: set[str] = set()
    found: list[Entry] = []

    for target in targets:
        name = target.name
        base = SERVICE_PREFIX + (slug(name) or "service")
        identifier, number = base, 1

        while identifier in taken:
            number += 1
            identifier = f"{base}-{number}"

        taken.add(identifier)
        found.append(
            Entry(
                id=identifier,
                kind=SERVICE,
                lowest=ANONYMOUS,
                category=target.category,
                name=name,
                url=target.url,
            )
        )

    return tuple(found)


def build_table(entries: Iterable[Entry], overrides: Mapping[str, frozenset[str]] | None = None) -> Table:
    """The table: every entry with its audience (the owner's choice, else the default) and its effective one."""

    kept = tuple(entries)
    choices = overrides or {}
    known = [entry.id for entry in kept]

    if len(set(known)) != len(known):
        repeated = sorted({identifier for identifier in known if known.count(identifier) > 1})
        raise ValueError(f"the access table lists an id twice: {', '.join(repeated)}")

    rows = []

    for entry in kept:
        audience = frozenset(choices.get(entry.id, entry.default))
        rows.append(Row(entry, audience, audience & allowed_by(entry.lowest)))

    return Table(tuple(rows), tuple(sorted(set(choices) - set(known))))
