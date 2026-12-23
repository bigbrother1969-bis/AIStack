"""
The two files the exposure page reads and the one it writes (`ADR-0038`, X2 and X4): the tunnel snapshot of the
host, and the owner's wishes (`exposure_owner.yml`).

The snapshot is read as a whole or not at all: a file that is missing, unreadable, cut short or older than
`MAX_AGE` is `None`, never a partial answer. The wishes (`exposure_owner.yml`) hold only what the owner asked
for; a missing or empty file means no wish, and a wrong shape is a `ValueError` the caller says out loud
rather than guesses around.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from aistack.access.exposure import HOST_PREFIX, Snapshot, Wishes, parse_snapshot
from aistack.access.model import SERVICE_PREFIX


def read_snapshot(path: Path, now: datetime) -> Snapshot | None:
    """The snapshot in `path` if it is there, whole and recent at `now`; otherwise `None`."""

    try:
        snapshot = parse_snapshot(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None

    return snapshot if snapshot.fresh(now) else None


HOST_ID = re.compile(
    r"^host:[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$"
)


def _is_id(identifier: str) -> bool:
    """A service of the catalogue (`service:…`) or a name of the tunnel no service carries (`host:<name>`)."""

    return (
        identifier.startswith(SERVICE_PREFIX) or HOST_ID.match(identifier) is not None
    )


def _identifiers(path: Path, data: dict[str, Any], key: str) -> frozenset[str]:
    value = data.get(key) or []

    if not isinstance(value, list):
        raise ValueError(f"exposure wishes {path}: `{key}` must be a list")

    found: set[str] = set()

    for item in value:
        if not isinstance(item, str) or not _is_id(item):
            raise ValueError(
                f"exposure wishes {path}: `{key}` lists {item!r}; expected a `{SERVICE_PREFIX}…` or `{HOST_PREFIX}<name>` id"
            )

        found.add(item)

    return frozenset(found)


def load_wishes(path: Path) -> Wishes:
    """The wishes in `path`; a missing or empty file means none. A wrong shape is a `ValueError`."""

    if not path.is_file():
        return Wishes()

    with path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream) or {}

    if not isinstance(data, dict):
        raise ValueError(f"exposure wishes {path}: expected a mapping")

    paths = data.get("admin_paths") or {}

    if not isinstance(paths, dict):
        raise ValueError(f"exposure wishes {path}: `admin_paths` must be a mapping")

    admin: dict[str, tuple[str, ...]] = {}

    for identifier, listed in paths.items():
        if not isinstance(identifier, str) or not _is_id(identifier):
            raise ValueError(
                f"exposure wishes {path}: `admin_paths` names {identifier!r}; expected a `{SERVICE_PREFIX}…` id"
            )

        if not isinstance(listed, list) or not all(
            isinstance(item, str) and item.startswith("/") for item in listed
        ):
            raise ValueError(
                f"exposure wishes {path}: {identifier} must list paths that start with `/`"
            )

        admin[identifier] = tuple(listed)

    return Wishes(
        internet=_identifiers(path, data, "internet"),
        own_account=_identifiers(path, data, "own_account"),
        public_by_design=_identifiers(path, data, "public_by_design"),
        admin_paths=admin,
    )


HEADER = """\
# AIStack — what the owner wants on the Internet (ADR-0038 § 7): the choices of an administrator.
#
# `internet:`         the services wanted on the Internet. Everything else stays private.
# `own_account:`      the services protected by a sign-in of their own.
# `public_by_design:` the services meant for everyone (a public website).
# A service is on the Internet only if it is in `internet` AND in one of the two classes: the code refuses
# the rest. `admin_paths:` lists, per service, paths that must never answer from the Internet.
# Written by the exposure page; editing it by hand works too.
"""


def render_wishes(wishes: Wishes) -> str:
    """The file's text for `wishes`: the header, then the lists sorted, empty ones left out."""

    body: dict[str, Any] = {}

    for key, ids in (
        ("internet", wishes.internet),
        ("own_account", wishes.own_account),
        ("public_by_design", wishes.public_by_design),
    ):
        if ids:
            body[key] = sorted(ids)

    if wishes.admin_paths:
        body["admin_paths"] = {
            identifier: list(paths)
            for identifier, paths in sorted(wishes.admin_paths.items())
        }

    text: str = (
        yaml.safe_dump(
            body, allow_unicode=True, default_flow_style=None, sort_keys=False
        )
        if body
        else ""
    )

    return HEADER + ("\n" + text if text else "")
