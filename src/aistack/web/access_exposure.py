"""
*Exposition des services*: what the Cloudflare tunnel lets in, set against what the owner wants (`ADR-0038` § 7, X3).

Read only. The snapshot the host collector writes (`security-host/tunnel-ingress.txt`) and the owner's wishes
(`exposure_owner.yml`) go through `aistack.access.exposure_view`; this adapter reads the two files and draws the
page. A snapshot that is missing or old judges nothing; wishes that cannot be read stop the gaps, not the page.
The route lives on the router of *Accès par profil* (same prefix, same guard): the screen is the administrator's.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from fastapi import Request
from fastapi.responses import Response

from aistack.access.exposure import Wishes
from aistack.access.exposure_files import load_wishes, read_snapshot
from aistack.access.exposure_view import build_view
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.web.access import access_table
from aistack.web.templating import templates

HOST_DIR = "security-host"
SNAPSHOT = "tunnel-ingress.txt"

Clock = Callable[[], datetime]


def now() -> datetime:
    return datetime.now(timezone.utc)


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def exposure_page(request: Request, base: str) -> Response:
    language = _language(request)
    paths = request.app.state.paths
    clock: Clock = getattr(request.app.state, "exposure_clock", now)
    snapshot = read_snapshot(
        Path(request.app.state.generated_dir) / HOST_DIR / SNAPSHOT, clock()
    )
    wishes, wishes_ok = Wishes(), True

    try:
        wishes = load_wishes(paths.exposure_owner)
    except (OSError, ValueError, yaml.YAMLError):
        wishes_ok = False

    context: dict[str, Any] = {
        "base": base,
        **build_view(
            access_table(request), snapshot, wishes, language.t, wishes_ok=wishes_ok
        ),
        **language.context(),
    }
    response = templates.TemplateResponse(
        request=request, name="access/exposure.html", context=context
    )

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response
