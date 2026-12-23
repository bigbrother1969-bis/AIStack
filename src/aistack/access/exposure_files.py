"""
The two files the exposure page reads (`ADR-0038`, X2): the tunnel snapshot of the host and the owner's wishes.

The snapshot is read as a whole or not at all: a file that is missing, unreadable, cut short or older than
`MAX_AGE` is `None`, never a partial answer. The wishes (`exposure_owner.yml`) hold only what the owner asked
for; a missing or empty file means no wish, and a wrong shape is a `ValueError` the caller says out loud
rather than guesses around.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from aistack.access.exposure import Snapshot, Wishes, parse_snapshot
from aistack.access.model import SERVICE_PREFIX


def read_snapshot(path: Path, now: datetime) -> Snapshot | None:
    """The snapshot in `path` if it is there, whole and recent at `now`; otherwise `None`."""

    try:
        snapshot = parse_snapshot(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None

    return snapshot if snapshot.fresh(now) else None


def _identifiers(path: Path, data: dict[str, Any], key: str) -> frozenset[str]:
    value = data.get(key) or []

    if not isinstance(value, list):
        raise ValueError(f"exposure wishes {path}: `{key}` must be a list")

    found: set[str] = set()

    for item in value:
        if not isinstance(item, str) or not item.startswith(SERVICE_PREFIX):
            raise ValueError(f"exposure wishes {path}: `{key}` lists {item!r}; expected a `{SERVICE_PREFIX}…` id")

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
        if not isinstance(identifier, str) or not identifier.startswith(SERVICE_PREFIX):
            raise ValueError(
                f"exposure wishes {path}: `admin_paths` names {identifier!r}; expected a `{SERVICE_PREFIX}…` id"
            )

        if not isinstance(listed, list) or not all(isinstance(item, str) and item.startswith("/") for item in listed):
            raise ValueError(f"exposure wishes {path}: {identifier} must list paths that start with `/`")

        admin[identifier] = tuple(listed)

    return Wishes(
        internet=_identifiers(path, data, "internet"),
        own_account=_identifiers(path, data, "own_account"),
        admin_paths=admin,
    )
