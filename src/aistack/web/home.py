"""
The homepages (`ADR-0038`, B4): `/home`, made at each request from the access table.

One page, three contents. Anonymous people and users get the light homepage, `advanced` people the diagnostic one,
administrators the full one. Each is a set of cards: the screens of AIStack the person may open and the services of the
house the administrator ticked for their profile. There is no gauge, finding or machine state on it, for any profile.

A screen served on the local network only is not offered from the public address, where it would lead nowhere. The page
is always reachable: it only shows what the table allows, so a person with no right to anything sees an empty page and
the way to sign in.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from aistack.access import ANONYMOUS, SCREEN, Row
from aistack.access.home import (
    ADMIN_HOME,
    ADVANCED_HOME,
    LIGHT,
    by_category,
    href_of,
    screens_for,
    services_for,
    variant_of,
)
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.web.access import access_table
from aistack.web.access_settings import CATEGORY_NAMES, SCREEN_NAMES
from aistack.web.authentication import current_profile, current_session
from aistack.web.exposure import PUBLIC, arrival_port, serve_on_lan_only
from aistack.web.frame import frame_context
from aistack.web.templating import templates

PATH = "/home"

# Served on the public listener without a prefix: the homepage is not a screen of the table, it is what the table is
# shown through, so a person is never refused it.
router = APIRouter(dependencies=[PUBLIC])

# Literal keys, so the catalog test sees every one of them.
HEADINGS = {LIGHT: "home.heading.light", ADVANCED_HOME: "home.heading.advanced", ADMIN_HOME: "home.heading.admin"}
INTROS = {LIGHT: "home.intro.light", ADVANCED_HOME: "home.intro.advanced", ADMIN_HOME: "home.intro.admin"}
DESCRIPTIONS = {
    "simple": "home.desc.simple",
    "ask": "home.desc.ask",
    "help": "home.desc.help",
    "architecture": "home.desc.architecture",
    "health": "home.desc.health",
    "security": "home.desc.security",
    "troubleshooting": "home.desc.troubleshooting",
    "boot-check": "home.desc.boot_check",
    "restart-watch": "home.desc.restart_watch",
    "linux-services": "home.desc.linux_services",
    "footprint": "home.desc.footprint",
    "timemachine": "home.desc.timemachine",
    "arrivals": "home.desc.arrivals",
    "self-monitoring": "home.desc.self_monitoring",
    "ai-engines": "home.desc.ai_engines",
    "dock": "home.desc.dock",
    "selection": "home.desc.selection",
    "priority": "home.desc.priority",
    "network-discovery": "home.desc.network_discovery",
    "access-settings": "home.desc.access_settings",
    "console": "home.desc.console",
}

# What the homepage calls a screen when the settings page's own wording would not fit here.
NAMES = {"access-settings": "home.name.access_settings"}


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def lan_only_prefixes(request: Request) -> frozenset[str]:
    """The prefixes of the routers the application serves on the local network only."""

    return frozenset(
        prefix for prefix, _router, guard in request.app.state.routers if prefix and guard is serve_on_lan_only
    )


def on_lan(request: Request) -> bool:
    return arrival_port(request) == request.app.state.listeners.lan_port


def card(row: Row, t: Any) -> dict[str, str]:
    entry = row.entry

    if entry.kind == SCREEN:
        name_key = NAMES.get(entry.id) or SCREEN_NAMES.get(entry.id)
        description_key = DESCRIPTIONS.get(entry.id)
        name = t(name_key) if name_key else entry.id

        return {
            "name": name,
            "description": t(description_key) if description_key else "",
            "href": href_of(entry),
            "tooltip": t("home.tooltip.screen", name=name),
        }

    return {
        "name": entry.name,
        "description": entry.url.removeprefix("https://").removeprefix("http://").rstrip("/"),
        "href": entry.url,
        "tooltip": t("home.tooltip.service", name=entry.name),
    }


def _sections(request: Request, profile: str, t: Any) -> tuple[list[dict[str, Any]], int]:
    table = access_table(request)
    screens, left_out = screens_for(table, profile, lan_only_prefixes(request), on_lan(request))
    sections: list[dict[str, Any]] = []

    for category, rows in by_category(screens):
        key = CATEGORY_NAMES.get(category)
        sections.append(
            {
                "title": f"{t('access.section.screens')} — {t(key) if key else category}",
                "cards": [card(row, t) for row in rows],
            }
        )

    for category, rows in by_category(services_for(table, profile)):
        sections.append(
            {
                "title": f"{t('access.section.services')} — {category or t('access.category.unclassified')}",
                "cards": [card(row, t) for row in rows],
            }
        )

    return sections, left_out


def _profile(request: Request) -> str:
    if current_session(request) is None:
        return ANONYMOUS

    return current_profile(request) or ANONYMOUS


@router.get(PATH, response_class=HTMLResponse, include_in_schema=False)
def home(request: Request) -> Response:
    language = _language(request)
    profile = _profile(request)
    variant = variant_of(profile)
    sections, left_out = _sections(request, profile, language.t)

    context: dict[str, Any] = {
        "heading": language.t(HEADINGS[variant]),
        "intro": language.t(INTROS[variant]),
        "variant": variant,
        "sections": sections,
        "left_out": left_out,
        "signed_out": current_session(request) is None,
        "sign_in": f"/login?next={quote(PATH, safe='')}",
        **language.context(),
        **frame_context(request, language, guide_key="frame.aside.guide"),
    }

    response = templates.TemplateResponse(request=request, name="home/index.html", context=context)

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response
