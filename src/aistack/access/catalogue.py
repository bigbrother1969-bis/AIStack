"""
The screens of AIStack, as the access table knows them (`ADR-0038`).

For each screen: the lowest profile the code lets it be opened to, and who it
is open to when the owner has said nothing. `lowest` is a decision of the code
and of its tests, not of a file: Security is never a page for the public, and
no ticked box can make it one. `tests/unit/access` checks that this list and
the routers the application includes name the same screens.

Reading only: an action keeps its own right (`USER_ACTION`, `ADMIN_ACTION`),
whatever the table says of the screen that offers it.
"""

from __future__ import annotations

from aistack.access.model import ADMIN, ADVANCED, ANONYMOUS, SCREEN, USER, Entry

# Codes, not words: the settings page and the homepages say them in the reader's language.
HOUSE = "house"
INFORMATION = "information"
ASSISTANCE = "assistance"
DIAGNOSTIC = "diagnostic"
CONFIGURATION = "configuration"


def _screen(
    identifier: str,
    category: str,
    lowest: str,
    default: tuple[str, ...] = (),
    prefix: str = "",
    path: str = "",
) -> Entry:
    return Entry(
        id=identifier,
        kind=SCREEN,
        lowest=lowest,
        default=frozenset(default),
        category=category,
        prefix=prefix,
        path=path,
    )


SCREENS: tuple[Entry, ...] = (
    # The house, for the people who live in it.
    _screen("simple", HOUSE, USER, (USER, ADVANCED), prefix="/simple"),
    _screen("ask", ASSISTANCE, USER, (USER, ADVANCED), prefix="/ask"),
    # What says nothing of the machines.
    _screen("help", INFORMATION, ANONYMOUS, (ANONYMOUS, USER, ADVANCED), path="/help"),
    # What says how they are doing: never for someone with no session.
    _screen("architecture", INFORMATION, USER, (ADVANCED,), path="/architecture.html"),
    _screen("health", INFORMATION, USER, (ADVANCED,), path="/health.html"),
    # Read and diagnose: the advanced console.
    _screen("security", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/security"),
    _screen("troubleshooting", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/troubleshooting"),
    _screen("boot-check", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/boot-check"),
    _screen("restart-watch", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/restart-watch"),
    _screen("linux-services", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/linux-services"),
    _screen("footprint", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/footprint"),
    _screen("timemachine", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/timemachine"),
    _screen("arrivals", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/arrivals"),
    _screen("self-monitoring", DIAGNOSTIC, ADVANCED, (ADVANCED,), prefix="/self-monitoring"),
    # What sets the house up: read by an administrator unless the owner opens it.
    _screen("ai-engines", CONFIGURATION, ADVANCED, prefix="/ai-engines"),
    _screen("dock", CONFIGURATION, ADVANCED, prefix="/dock"),
    _screen("selection", CONFIGURATION, ADVANCED, prefix="/selection"),
    _screen("priority", CONFIGURATION, ADVANCED, prefix="/priority"),
    _screen("network-discovery", CONFIGURATION, ADVANCED, prefix="/network-discovery"),
    # This page: the administrator's alone, whatever the table says.
    _screen("access-settings", CONFIGURATION, ADMIN, prefix="/access"),
    # The full console page: an administrator's, until the routing of 2.7 says otherwise (ADR-0038 B6).
    _screen("console", HOUSE, ADMIN, path="/console.html"),
)
