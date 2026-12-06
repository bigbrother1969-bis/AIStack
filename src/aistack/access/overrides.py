"""
What an administrator ticked, kept in `access_owner.yml` (`ADR-0038`).

The file holds only the owner's choices: `access:` maps an entry's id to the
profiles it is open to (`[]`: closed to all but administrators). What is not
in it keeps the shipped default, so a screen added by a new version is never
hidden by an old file. Read here, written by the settings page through the
governed declaration write.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from aistack.access.model import TICKABLE

HEADER = """\
# AIStack — who sees what (ADR-0038): the choices of an administrator.
#
# `access:` maps the id of a screen or of a service to the profiles it is
# open to: anonymous, user, advanced. `[]` closes it to everyone but
# administrators, who reach everything. What this file does not mention keeps
# the default AIStack ships with. A screen can never be opened beyond what its
# code allows. Written by the settings page; editing it by hand works too.
"""


def load_overrides(path: Path) -> dict[str, frozenset[str]]:
    """The choices in `path`; a missing or empty file means none. A wrong profile or shape is a `ValueError`."""

    if not path.is_file():
        return {}

    with path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream) or {}

    if not isinstance(data, dict):
        raise ValueError(f"access choices {path}: expected a mapping")

    access = data.get("access") or {}

    if not isinstance(access, dict):
        raise ValueError(f"access choices {path}: `access` must be a mapping")

    found: dict[str, frozenset[str]] = {}

    for identifier, profiles in access.items():
        if not isinstance(profiles, list):
            raise ValueError(f"access choices {path}: {identifier} must be a list of profiles")

        unknown = [profile for profile in profiles if profile not in TICKABLE]

        if unknown:
            raise ValueError(
                f"access choices {path}: {identifier} names {', '.join(map(str, unknown))}; "
                f"expected {', '.join(TICKABLE)}"
            )

        found[str(identifier)] = frozenset(profiles)

    return found


def render_overrides(choices: dict[str, frozenset[str]]) -> str:
    """The file's text for `choices`: the header, then one line per entry, sorted, profiles in a fixed order."""

    body = {
        identifier: [profile for profile in TICKABLE if profile in profiles]
        for identifier, profiles in sorted(choices.items())
    }

    text: str = yaml.safe_dump({"access": body}, allow_unicode=True, default_flow_style=None, sort_keys=True)

    return HEADER + "\n" + text
