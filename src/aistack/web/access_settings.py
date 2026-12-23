"""
*Accès par profil*: which profile sees which screen and which service (`ADR-0038`, B3).

A thin adapter over `aistack.access`. The administrator ticks, for each screen of AIStack and each service of
the house, the profiles it is shown to; the choices are written whole to `access_owner.yml` through the governed
write (a copy of the previous file, a record of who changed what). A box past what the code allows is greyed and
never kept. For a service of the house a box decides the card only: what protects the service itself is its
tunnel, the reverse proxy and its own sign-in, and the page says so.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from aistack.access import (
    ADVANCED,
    ANONYMOUS,
    SCREEN,
    SERVICE,
    TICKABLE,
    USER,
    Row,
    Table,
    render_overrides,
)
from aistack.access.form import choices_from_form, describe_changes
from aistack.access.model import allowed_by
from aistack.declaration import write_declaration
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.web.access import access_table, screen_access
from aistack.web.access_exposure import exposure_page, exposure_save, exposure_script
from aistack.web.authentication import ADMIN_ACTION, current_session
from aistack.web.exposure import PUBLIC
from aistack.web.templating import templates

PREFIX = "/access"
# The change record keeps the reason; it is cut here so one very long save stays a line.
MAX_REASON = 300

router = APIRouter(dependencies=[PUBLIC, screen_access("access-settings")])

# Literal keys, so the catalog test sees every one of them.
SCREEN_NAMES = {
    "simple": "access.screen.simple",
    "ask": "access.screen.ask",
    "help": "access.screen.help",
    "architecture": "access.screen.architecture",
    "health": "access.screen.health",
    "security": "access.screen.security",
    "troubleshooting": "access.screen.troubleshooting",
    "boot-check": "access.screen.boot_check",
    "restart-watch": "access.screen.restart_watch",
    "linux-services": "access.screen.linux_services",
    "footprint": "access.screen.footprint",
    "timemachine": "access.screen.timemachine",
    "arrivals": "access.screen.arrivals",
    "self-monitoring": "access.screen.self_monitoring",
    "ai-engines": "access.screen.ai_engines",
    "dock": "access.screen.dock",
    "selection": "access.screen.selection",
    "priority": "access.screen.priority",
    "network-discovery": "access.screen.network_discovery",
    "access-settings": "access.screen.access_settings",
    "console": "access.screen.console",
}
CATEGORY_NAMES = {
    "house": "access.category.house",
    "information": "access.category.information",
    "assistance": "access.category.assistance",
    "diagnostic": "access.category.diagnostic",
    "configuration": "access.category.configuration",
}
COLUMN_NAMES = {
    ANONYMOUS: "access.column.anonymous",
    USER: "access.column.user",
    ADVANCED: "access.column.advanced",
}


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def _row(row: Row, t: Any) -> dict[str, Any]:
    entry = row.entry

    if entry.kind == SCREEN:
        key = SCREEN_NAMES.get(entry.id)
        label = t(key) if key else entry.id
        hint = entry.prefix or entry.path
    else:
        label = entry.name
        hint = entry.url

    return {
        "id": entry.id,
        "label": label,
        "hint": hint,
        "allowed": allowed_by(entry.lowest),
        "checked": row.effective,
    }


def _sections(table: Table, t: Any) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []

    for category, rows in table.grouped(SCREEN):
        key = CATEGORY_NAMES.get(category)
        sections.append(
            {
                "title": f"{t('access.section.screens')} — {t(key) if key else category}",
                "rows": [_row(row, t) for row in rows],
            }
        )

    for category, rows in table.grouped(SERVICE):
        sections.append(
            {
                "title": f"{t('access.section.services')} — {category or t('access.category.unclassified')}",
                "rows": [_row(row, t) for row in rows],
            }
        )

    return sections


@router.get("", response_class=HTMLResponse, include_in_schema=False)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> Response:
    language = _language(request)
    table = access_table(request)

    context: dict[str, Any] = {
        "base": PREFIX,
        "sections": _sections(table, language.t),
        "columns": [(profile, language.t(COLUMN_NAMES[profile])) for profile in TICKABLE],
        "stale": len(table.unknown),
        "status": request.query_params.get("status"),
        **language.context(),
    }

    response = templates.TemplateResponse(request=request, name="access/index.html", context=context)

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


@router.post("/save", include_in_schema=False, dependencies=[ADMIN_ACTION])
async def save(request: Request) -> RedirectResponse:
    """Write the choices of the form, whole, and say what changed."""

    form = await request.form()
    table = access_table(request)
    choices = choices_from_form(table, {key: str(value) for key, value in form.items()})
    changes = describe_changes(table, choices)
    path = request.app.state.paths.access_owner
    session = current_session(request)
    language = _language(request)

    if changes or table.unknown or path.exists():
        write_declaration(
            request.app.state.kernel.services.transactions,
            request.app.state.generated_dir,
            path,
            render_overrides(choices),
            author=(session.name or session.subject) if session is not None else "",
            reason=f"access screen: {'; '.join(changes) or 'no visible change'}"[:MAX_REASON],
            copy_label="acces",
        )
        request.app.state.access_cache = None

    status = language.t("access.status.saved", count=len(changes)) if changes else language.t("access.status.unchanged")

    return RedirectResponse(f"{PREFIX}/?status={quote(status)}", status_code=303)


@router.get("/exposure", response_class=HTMLResponse, include_in_schema=False)
def exposure(request: Request) -> Response:
    """What the tunnel lets in from the Internet, set against what the owner wants (read only)."""

    return exposure_page(request, PREFIX)


@router.post("/exposure/save", include_in_schema=False, dependencies=[ADMIN_ACTION])
async def exposure_save_route(request: Request) -> RedirectResponse:
    """Write the wishes of the exposure form, whole, and say what changed."""

    return await exposure_save(request, PREFIX)


@router.get("/exposure/script", include_in_schema=False)
def exposure_script_route(request: Request) -> Response:
    """The script that makes the tunnel say what the owner wants (shown and downloaded, never run by AIStack)."""

    return exposure_script(request)
