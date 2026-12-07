"""
The guard of a screen, asked of the access table (`ADR-0038`, B2).

`screen_access("security")` is a route dependency like `SIGNED_IN_ONLY`: it lets
the request through when the table says the person's profile reaches that
screen, sends someone with no session to sign in, and refuses the others with
the reason in their language. The table is read from the files each time they
change (the services of `cmdb_probe_targets.yml`, the choices of
`access_owner.yml`) and kept between two changes. A file that cannot be read
never shuts the owner out: the table falls back on what AIStack ships.

It decides who may *read* a screen. An action keeps its own right
(`USER_ACTION`, `ADMIN_ACTION`), asked after this one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import Depends, Request

from aistack.access import (
    ADMIN,
    ANONYMOUS,
    SCREENS,
    Entry,
    Table,
    build_table,
    load_overrides,
    service_entries,
)
from aistack.architecture.yaml.cmdb_targets_store import load_cmdb_probe_targets_yaml
from aistack.web.authentication import (
    ADMIN_NETWORK,
    Refused,
    SignInRequired,
    _came_from,
    current_profile,
    current_session,
    identity_profile,
)

NOT_ALLOWED = "auth.forbidden.not_allowed"


def _stamp(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _read(cmdb: Path, owner: Path) -> Table:
    services: tuple[Entry, ...] = ()
    choices: dict[str, frozenset[str]] = {}

    try:
        services = service_entries(load_cmdb_probe_targets_yaml(cmdb))
    except (OSError, ValueError, yaml.YAMLError):
        pass

    try:
        choices = load_overrides(owner)
    except (OSError, ValueError, yaml.YAMLError):
        pass

    return build_table((*SCREENS, *services), choices)


def access_table(request: Request) -> Table:
    """The table as the files say it now; read again only when one of them changed."""

    paths = request.app.state.paths
    cmdb: Path = paths.cmdb_probe_targets
    owner: Path = paths.access_owner
    key = (cmdb, _stamp(cmdb), owner, _stamp(owner))
    cached = getattr(request.app.state, "access_cache", None)

    if cached is not None and cached[0] == key:
        table: Table = cached[1]
        return table

    table = _read(cmdb, owner)
    request.app.state.access_cache = (key, table)

    return table


def screen_access(entry_id: str) -> Any:
    """The dependency of the screen `entry_id` of the access table."""

    def check(request: Request) -> None:
        session = current_session(request)
        profile = ANONYMOUS if session is None else current_profile(request)

        if access_table(request).allows(entry_id, profile):
            return

        if session is None:
            raise SignInRequired(_came_from(request))

        # An administrator on the public address is an advanced person there (ADR-0038 § 7): say where to go.
        if identity_profile(request) == ADMIN:
            raise Refused(ADMIN_NETWORK)

        raise Refused(NOT_ALLOWED)

    return Depends(check)
