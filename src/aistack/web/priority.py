"""*Priorité CPU*: which containers are boosted, throttled or left alone. LAN only.

A thin adapter over `aistack.priority.screen`. Docker containers come from
`app.state.discover_containers` so tests can replace it.
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from aistack.declaration import write_declaration
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.priority.screen import definition_from_form, priority_rows
from aistack.priority.yaml import (
    load_resource_priority_yaml,
    render_resource_priority_yaml,
)
from aistack.web.access import screen_access
from aistack.web.authentication import ADMIN_ACTION, current_session
from aistack.web.exposure import LAN_ONLY
from aistack.web.templating import templates

PREFIX = "/priority"

router = APIRouter(dependencies=[LAN_ONLY, screen_access("priority")])


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


@router.get("", response_class=HTMLResponse, include_in_schema=False)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> Response:
    language = _language(request)
    definition = load_resource_priority_yaml(request.app.state.paths.resource_priority)

    context: dict[str, object] = {
        "base": PREFIX,
        "rows": priority_rows(definition, request.app.state.discover_containers()),
        "unlimited_cpus": definition.unlimited_cpus,
        "grace_seconds": definition.grace_seconds,
        "default_throttled_cpus": definition.background.default_throttled_cpus,
        "status": request.query_params.get("status"),
        **language.context(),
    }

    response = templates.TemplateResponse(
        request=request, name="priority/index.html", context=context
    )

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


@router.post("/save", include_in_schema=False, dependencies=[ADMIN_ACTION])
async def save(request: Request) -> RedirectResponse:
    """Rewrite the governed definition from the form, for the rows it showed."""

    path = request.app.state.paths.resource_priority
    form = await request.form()
    current = load_resource_priority_yaml(path)
    names = {row.name for row in priority_rows(current, request.app.state.discover_containers())}

    updated = definition_from_form(
        current, names, {key: str(value) for key, value in form.items()}
    )
    session = current_session(request)
    write_declaration(
        request.app.state.kernel.services.transactions,
        request.app.state.generated_dir,
        path,
        render_resource_priority_yaml(updated),
        author=(session.name or session.subject) if session is not None else "",
        reason="priority screen: the CPU priorities saved",
    )

    status = _language(request).t(
        "priority.status.saved",
        priority=len(updated.priority),
        throttled=len(updated.background.containers),
    )

    return RedirectResponse(f"{PREFIX}/?status={quote(status)}", status_code=303)
