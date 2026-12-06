"""*Services Linux*: the Linux Services Runtime Catalog (LS2), by host
(LS3c, `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`).

Reading only, LAN only: shows the catalog `linux_services.discover` last
wrote to disk — never a live SSH scan on every page load, the same
reasoning `aistack.health.domains.linux_services_gap_domain` already
states for the cockpit's own domain over the same file. No action here,
the same as `footprint` and `arrivals`' own reading parts: the scan is
triggered on demand, outside this screen (`python -m
aistack.cli.linux_services_discover`), never from a page load.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import PageLanguage, page_language
from aistack.kernel.catalog import Catalog, CatalogItem, catalog_from_dict
from aistack.web.access import screen_access
from aistack.web.exposure import LAN_ONLY
from aistack.web.templating import templates

PREFIX = "/linux-services"
CATALOG_FILE = "linux-services-catalog.json"

router = APIRouter(dependencies=[LAN_ONLY, screen_access("linux-services")])


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def by_host(catalog: Catalog) -> list[tuple[str, list[CatalogItem]]]:
    """Catalog items grouped by host, each host's services sorted by name —
    hosts sorted too, so the page's order never depends on scan order."""

    hosts: dict[str, list[CatalogItem]] = {}

    for item in catalog.items:
        hosts.setdefault(item.metadata.get("host", ""), []).append(item)

    return sorted(
        (host, sorted(items, key=lambda item: item.metadata.get("service", "")))
        for host, items in hosts.items()
    )


@router.get("", response_class=HTMLResponse, include_in_schema=False)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> Response:
    language = _language(request)
    path = request.app.state.generated_dir / CATALOG_FILE
    error = ""
    hosts: list[tuple[str, list[CatalogItem]]] = []

    if not path.exists():
        error = "missing"
    else:
        try:
            data: Any = json.loads(path.read_text(encoding="utf-8"))
            hosts = by_host(catalog_from_dict(data))
        except (ValueError, OSError, KeyError, TypeError):
            error = "invalid"

    context: dict[str, object] = {
        "base": PREFIX,
        "error": error,
        "hosts": hosts,
        **language.context(),
    }

    response = templates.TemplateResponse(request=request, name="linux_services/index.html", context=context)

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response
