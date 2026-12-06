"""`/self-monitoring/`: whether AIStack's own render pipeline — `console_render`
and `health_render` — is still producing pages at all (CADRAGE 2026-11-29,
auto-detection-pannes-pipeline-rendu, point 7).

The state read here is written by the vigil (`aistack.vigil.self_monitoring`),
independently of whichever render may be broken, so it stays readable even
when both have been failing since the very first pass. `/self-monitoring/state`
is this page's own live pill, the same shape `/boot-state` already is: a
signed-in person's console page fills the cartouche's static placeholder from
it. The "Demander à l'IA" button is admin-only, routed through
`self_monitoring.detail` (`internal_only` in `ai_policy.yml`: these are
AIStack's own operational facts, never anything a person typed) — same scheme
as CN7/CN4.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from aistack.ai_runtime.reasoning_history import record_ai_reasoning
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER, Translator
from aistack.i18n.web import PageLanguage, page_language
from aistack.troubleshooting.guide import (
    OPERATIONS,
    describe_unreachable,
    run_diagnosis,
)
from aistack.vigil import self_monitoring
from aistack.web.access import screen_access
from aistack.web.authentication import (
    ADMIN,
    ADMIN_ACTION,
    current_profile,
    current_session,
)
from aistack.web.exposure import PUBLIC
from aistack.web.templating import templates

PREFIX = "/self-monitoring"
STATE_PATH = "/self-monitoring/state"

router = APIRouter(dependencies=[PUBLIC, screen_access("self-monitoring")])
state_router = APIRouter(dependencies=[PUBLIC])


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


def _state_path(request: Request):
    return request.app.state.generated_dir / "self-monitoring.json"


@state_router.get(STATE_PATH, include_in_schema=False)
def state(request: Request) -> JSONResponse:
    """The cartouche's own pill: a signed-in person only (anyone else gets `{}`),
    like `/boot-state`."""

    if current_session(request) is None:
        return JSONResponse({})

    t = _language(request).t
    broken = self_monitoring.failing(self_monitoring.read_state(_state_path(request)))

    if broken:
        return JSONResponse(
            {"ok": False, "text": t("self_monitoring.badge.failing"), "title": t("self_monitoring.badge.failing_title")}
        )

    return JSONResponse(
        {"ok": True, "text": t("self_monitoring.badge.ok"), "title": t("self_monitoring.badge.ok_title")}
    )


def _sessions(request: Request) -> dict[str, dict[str, object]]:
    sessions: dict[str, dict[str, object]] = request.app.state.self_monitoring_sessions
    return sessions


def _session_key(subject: str, module: str) -> str:
    return f"{subject}:{module}"


def _ai_row(t: Translator, request: Request, module: str) -> dict[str, object]:
    """The admin-only button state for one failing render — same shape
    `boot_check._ai_row` builds for one control in anomaly."""

    person = current_session(request)
    subject = person.subject if person is not None else ""
    session = _sessions(request).get(_session_key(subject, module))
    answers = session["answers"] if session else {}  # type: ignore[index]
    opinions = []
    for operation in OPERATIONS:
        answer = answers.get(operation)  # type: ignore[attr-defined]
        if answer is None:
            continue
        unreachable = ""
        if not answer.reachable:
            message_key, parameters = describe_unreachable(answer.unreachable_reason)
            unreachable = t(message_key, **parameters)
        opinions.append(
            {
                "operation": operation,
                # Built at runtime like `label` below: the key's suffix is one
                # of `OPERATIONS`, checked by its own test, not the generic
                # "every key a screen asks for" scan.
                "label": t(f"self_monitoring.ai.label.{operation}"),
                "answer": answer,
                "unreachable": unreachable,
            }
        )

    return {
        "asked": bool(session and session.get("asked")),
        "pending": bool(session and session.get("asked")) and len(answers) < len(OPERATIONS),  # type: ignore[arg-type]
        "opinions": opinions,
    }


@router.get("", response_class=HTMLResponse, include_in_schema=False)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> Response:
    language = _language(request)
    t = language.t
    admin = current_profile(request) == ADMIN
    found = self_monitoring.read_state(_state_path(request))

    rows = [
        {
            "module": module,
            # Built at runtime like `ai.label` above: the key's suffix is one
            # of `self_monitoring.WATCHED`'s own last segments, checked by its
            # own test, not the generic scan.
            "label": t(f"self_monitoring.module.{module.rsplit('.', 1)[-1]}"),
            "ok": bool(module_state.get("ok", True)),
            "since": (module_state.get("since") or "")[:16].replace("T", " "),
            "detail": module_state.get("detail") or "",
            "ai": _ai_row(t, request, module) if admin and not module_state.get("ok", True) else None,
        }
        for module, module_state in ((name, found.get(name, {})) for name in self_monitoring.WATCHED)
    ]

    context: dict[str, object] = {"base": PREFIX, "rows": rows, "is_admin": admin, **language.context()}
    response = templates.TemplateResponse(request=request, name="self_monitoring/index.html", context=context)

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


@router.post("/ask/{module:path}", include_in_schema=False, dependencies=[ADMIN_ACTION])
def ask(request: Request, module: str) -> RedirectResponse:
    """Ask the AI Runtime about one render in anomaly, in the background, once per
    session — same scheme CN7's `/boot-check/ask/{control}` already is."""

    target = RedirectResponse(f"{PREFIX}/", status_code=303)

    if module not in self_monitoring.WATCHED:
        return target

    generated_dir = request.app.state.generated_dir
    found = self_monitoring.read_state(_state_path(request))
    module_state = found.get(module)
    if module_state is None or module_state.get("ok", True):
        return target

    person = current_session(request)
    subject = person.subject if person is not None else ""
    key = _session_key(subject, module)
    sessions = _sessions(request)
    session = sessions.get(key)
    if session is not None and session.get("asked"):
        return target

    session = {"answers": {}, "asked": True}
    sessions[key] = session
    the_finding = self_monitoring.finding(module, module_state)
    history = generated_dir / "ai-reasoning"
    ask_ai = request.app.state.ask_self_monitoring
    language = _language(request)

    def run() -> None:
        run_diagnosis(
            the_finding,
            language.lang,
            session["answers"],  # type: ignore[arg-type]
            ask_ai,
            lambda found_, done: record_ai_reasoning(found_, done, history),
            context=the_finding.evidence_text(),
        )

    request.app.state.run_in_background(run)
    return target


# Injected before `</body>` for a signed-in person: on a page with the
# cartouche's indicator it asks `/self-monitoring/state` and says whether the
# render pipeline is currently producing pages, elsewhere it does nothing. The
# console page itself stays script-free, and keeps its static label when
# nobody is signed in — same scheme as CN7's `boot_check.SNIPPET`.
SNIPPET = """<script>
(function () {
  var mark = document.getElementById("self-monitoring-indicator");
  if (!mark || !window.fetch) { return; }
  fetch("/self-monitoring/state" + window.location.search, { credentials: "same-origin", headers: { "Accept": "application/json" } })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .then(function (found) {
      if (!found || typeof found.ok !== "boolean") { return; }
      mark.textContent = found.text;
      mark.className = "domain-badge badge-" + (found.ok ? "clean" : "alert");
      mark.title = found.title;
    })
    .catch(function () {});
})();
</script>
"""
