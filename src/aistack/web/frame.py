"""
What a page of the web application takes from the console's frame (`ADR-0038`, B5b).

The simplified console and the homepages carry the console's left column (logo, notices, link to the method, session,
language switch). The consoles show the occupation of the data disks, read at each request; the advanced console also
shows the health banner, read only, as the full console wrote it the last time it was generated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import Request

from aistack.console.identity import load_console_identity
from aistack.i18n.pages import page_file
from aistack.i18n.web import PageLanguage
from aistack.renderers.console.frame import FRAME_STYLE
from aistack.renderers.console.html import render_aside
from aistack.renderers.disks import render_disk_gauges
from aistack.vigil.disk_gauges import read_gauges

# Written beside `console.html` each time the console is generated: the health banner, the same HTML it carries.
BANNER_PAGE = "console-banner.html"


def frame_context(
    request: Request, language: PageLanguage, top_href: str = "/home", guide_key: str = "console.aside.guide"
) -> dict[str, Any]:
    """The left column and the styles a template needs; both are HTML to be written as they are."""

    from aistack.__main__ import declared_version

    declared = request.app.state.languages
    identity = load_console_identity(lang=language.lang, languages=declared)

    return {
        "aside": render_aside(language.t, declared, identity, declared_version(), top_href, guide_key),
        "frame_style": FRAME_STYLE,
    }


def disks_html(request: Request, language: PageLanguage) -> str:
    """The gauges of the data disks; when none can be read, the section says they were not measured."""

    try:
        disks = read_gauges(request.app.state.generated_dir, datetime.now(timezone.utc))
    except (OSError, ValueError):
        disks = None

    return render_disk_gauges(disks or (), language.t)


def banner_html(request: Request, language: PageLanguage) -> str:
    """The health banner the console was last generated with, in the page's language; nothing before the first one."""

    generated = request.app.state.generated_dir
    reference = request.app.state.languages.reference

    for candidate in (page_file(generated, BANNER_PAGE, language.lang, reference), generated / BANNER_PAGE):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")

    return ""
