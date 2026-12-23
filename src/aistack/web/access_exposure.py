"""
*Exposition des services*: what the Cloudflare tunnel lets in, set against what the owner wants (`ADR-0038` § 7, X3, X4).

The snapshot the host collector writes (`security-host/tunnel-ingress.txt`) and the owner's wishes
(`exposure_owner.yml`) go through `aistack.access.exposure_view`; this adapter reads the two files, draws the page,
writes the wishes through the governed write (a copy of the previous file, a record of who changed what) and
hands out the script that makes the tunnel say what is wanted. AIStack never writes to the host: the script is
shown and downloaded, the owner runs it. A snapshot that is missing or old judges nothing and no script is
offered; wishes that cannot be read stop the gaps, not the page. The routes live on the router of
*Accès par profil* (same prefix, same guard): the screen is the administrator's.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from fastapi import Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response

from aistack.access.exposure import Wishes, judge, outside_entries
from aistack.access.exposure_files import load_wishes, read_snapshot, render_wishes
from aistack.access.exposure_form import describe_changes, wishes_from_form
from aistack.access.exposure_script import build_script
from aistack.access.exposure_view import build_view, script_inputs
from aistack.access.model import SERVICE, Entry
from aistack.declaration import write_declaration
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.web.access import access_table
from aistack.web.authentication import current_session
from aistack.web.templating import templates

HOST_DIR = "security-host"
SNAPSHOT = "tunnel-ingress.txt"
SCRIPT_NAME = "exposition-appliquer.sh"
# The change record keeps the reason; it is cut here so one very long save stays a line.
MAX_REASON = 300

Clock = Callable[[], datetime]


def now() -> datetime:
    return datetime.now(timezone.utc)


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def _entries(request: Request, snapshot: Any) -> list[Entry]:
    """The services of the catalogue, then the names of the tunnel that none of them carries."""

    table = access_table(request)
    entries = [row.entry for row in table.rows if row.entry.kind == SERVICE]

    return [*entries, *outside_entries(entries, snapshot)]


def _read(request: Request) -> tuple[Any, Wishes, bool]:
    """The snapshot (or `None`), the wishes, and whether the wishes could be read."""

    clock: Clock = getattr(request.app.state, "exposure_clock", now)
    snapshot = read_snapshot(
        Path(request.app.state.generated_dir) / HOST_DIR / SNAPSHOT, clock()
    )

    try:
        return snapshot, load_wishes(request.app.state.paths.exposure_owner), True
    except (OSError, ValueError, yaml.YAMLError):
        return snapshot, Wishes(), False


def exposure_page(request: Request, base: str) -> Response:
    language = _language(request)
    snapshot, wishes, wishes_ok = _read(request)

    context: dict[str, Any] = {
        "base": base,
        **build_view(
            access_table(request),
            snapshot,
            wishes,
            language.t,
            wishes_ok=wishes_ok,
            status=request.query_params.get("status", ""),
            status_bad=request.query_params.get("bad") == "1",
        ),
        **language.context(),
    }
    response = templates.TemplateResponse(
        request=request, name="access/exposure.html", context=context
    )

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


async def exposure_save(request: Request, base: str) -> RedirectResponse:
    """Write the wishes of the form, whole, and say what changed and what the ceiling refused."""

    form = await request.form()
    snapshot, previous, readable = _read(request)
    entries = _entries(request, snapshot)
    language = _language(request)

    if not readable:
        # Never overwrite a file that could not be read: it may hold what the owner wrote by hand.
        message = quote(language.t("access.exposure.status.unreadable"))

        return RedirectResponse(f"{base}/exposure?status={message}&bad=1", 303)

    wishes, refused = wishes_from_form(
        entries, {key: str(value) for key, value in form.items()}, previous
    )
    changes = describe_changes(entries, previous, wishes)
    path = request.app.state.paths.exposure_owner
    session = current_session(request)

    if changes or path.exists():
        write_declaration(
            request.app.state.kernel.services.transactions,
            request.app.state.generated_dir,
            path,
            render_wishes(wishes),
            author=(session.name or session.subject) if session is not None else "",
            reason=f"exposure screen: {'; '.join(changes) or 'no visible change'}"[
                :MAX_REASON
            ],
            copy_label="exposition",
        )

    status = (
        language.t("access.exposure.status.saved", count=len(changes))
        if changes
        else language.t("access.exposure.status.unchanged")
    )

    if refused:
        status += " " + language.t("access.exposure.status.refused", count=len(refused))

    bad = "&bad=1" if refused else ""

    return RedirectResponse(
        f"{base}/exposure?status={quote(status)}{bad}", status_code=303
    )


def exposure_script(request: Request) -> Response:
    """The script that makes the tunnel say what the owner wants; nothing without a recent snapshot."""

    snapshot, wishes, wishes_ok = _read(request)
    entries = _entries(request, snapshot)
    inputs = (
        script_inputs(judge(entries, snapshot, wishes), snapshot, wishes)
        if wishes_ok
        else None
    )

    if inputs is None:
        return PlainTextResponse(
            _language(request).t("access.exposure.script_unavailable"), status_code=409
        )

    public, private, guards = inputs
    clock: Clock = getattr(request.app.state, "exposure_clock", now)
    text = build_script(public, private, guards, clock().strftime("%Y-%m-%d %H:%M UTC"))

    return PlainTextResponse(
        text,
        headers={
            "content-disposition": f'attachment; filename="{SCRIPT_NAME}"',
            "cache-control": "no-store",
        },
    )
