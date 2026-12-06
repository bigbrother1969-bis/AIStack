"""
The frame the consoles share (`ADR-0038`, B5b): the left column and the styles of the banner and of the disks.

The full console draws them itself, in `aistack.renderers.console.html`. The simplified console and the homepages are
pages of the web application, drawn from templates; they take the same column and the same rules from here, cut out of
the console's own style rather than copied, so a change made to the console reaches every page that carries its frame.
"""

from __future__ import annotations

from aistack.renderers.console.html import _STYLE
from aistack.renderers.nav import PAGE_NAV_STYLE

_ASIDE_FROM = "/* Two columns."
_ASIDE_UNTIL = ".links { margin: 0; }"
_BANNER_FROM = ".health-cartouche {"


def _cut(text: str, start: str, end: str | None = None) -> str:
    """`text` from `start` up to `end` (or to its end); an anchor that moved is an error, not an empty style."""

    begin = text.index(start)
    stop = text.index(end, begin) if end is not None else len(text)

    return text[begin:stop]


# The two columns: the lockup, the notices, the link to the method, the session and the language switch.
ASIDE_STYLE = _cut(_STYLE, _ASIDE_FROM, _ASIDE_UNTIL)
# The health banner and the gauges of the disks, with the badges they use.
BANNER_STYLE = _cut(_STYLE, _BANNER_FROM)
FRAME_STYLE = f"{ASIDE_STYLE}\n{PAGE_NAV_STYLE}\n{BANNER_STYLE}"
