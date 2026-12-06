"""
Where each profile lands (`ADR-0038`, B6): the page that is theirs, at the root and after signing in.

Nobody sees the machine's state without being identified: the person who is not signed in opens the homepage, a user or
an advanced person the simplified console, an administrator the full console.
"""

from __future__ import annotations

from aistack.web.authentication import ADMIN, ADVANCED, USER

HOME_PATH = "/home"
SIMPLE_PATH = "/simple"
CONSOLE_PATH = "/console.html"


def landing_path(profile: str | None) -> str:
    """The page a profile opens by default; `None` is the person who is not signed in."""

    if profile == ADMIN:
        return CONSOLE_PATH
    if profile in (ADVANCED, USER):
        return SIMPLE_PATH

    return HOME_PATH
