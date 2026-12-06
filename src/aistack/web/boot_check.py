"""*Contrôles du démarrage*: how the host started, and whether all has been well since. ADR-0032, slice B3.

Two small things over what `aistack.cli.boot_check` writes (`boot-check.json`):

- the detail screen: every control and its result, the incidents since the
  start (a resolved one stays listed until the next start);
- `/boot-state`, the live answer the strip of the health cockpit asks for
  and draws, for a signed-in person only (anyone else gets `{}`), like the
  badges of `/pending`.

CN7 (`CADRAGE-2026-11-29-cn7-boot-check-expose-admin-ia.md`): the page is
public to anyone signed in (`PUBLIC` + `SIGNED_IN_ONLY`, no longer
`LAN_ONLY`) — reading the controls needs no admin right. What an admin gets
on top is a « Demander à l'IA » button on every control in anomaly (never on
a `skipped` one — nothing declared, nothing to diagnose), on every host
section including companions, routed through `boot_check.detail`
(`internal_only` in `ai_policy.yml`: the facts of a start stay on the
machines, like `boot_checks` already is). The route it posts to is the only
thing `ADMIN_ACTION`-gated; everything else on the page stays readable to
any signed-in profile.

Level 2 of the autonomy axis (`CADRAGE-2026-11-26-axe-directif-remplacer-l-admin.md`,
`CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`): the
`failed_units` control also gets an « Appliquer » button, one per unit it
lists, admin only. It never reads what the AI answered — the code alone
decides a unit is offered, because this page already lists it as failed —
and posts to its own `ADMIN_ACTION` route (`apply`), which asks
`aistack.boot_checks.actions` to restart it. The host's own root unit
revalidates the unit again, fresh, before touching anything; this page only
waits a few seconds for its answer and journals it next to the controls'
own history (`aistack.boot_checks.action_history`).

Otherwise reading only: the checks are run by the vigil and by the command,
the declaration is edited with the others.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from aistack.ai_runtime import call_journal
from aistack.ai_runtime.operations import RELEVANT
from aistack.ai_runtime.reasoning_history import pertinence_counts, record_ai_reasoning
from aistack.boot_checks.action_history import (
    ActionEvent,
    read_action_history,
    record_action,
)
from aistack.boot_checks.actions import request_restart_unit
from aistack.boot_checks.controls import ANOMALIES
from aistack.boot_checks.history import open_since, read_history
from aistack.boot_checks.load import load_boot_checks_yaml
from aistack.boot_checks.phrases import say
from aistack.boot_checks.quality import read_quality, unexplained
from aistack.boot_checks.screen import (
    LEVELS,
    companions,
    elapsed,
    merged,
    read_indicator,
    read_indicators,
)
from aistack.boot_checks.state import Verdict, read_verdict
from aistack.contracts.runtime_finding import MatchedLine, RuntimeFinding
from aistack.contracts.runtime_observation import LogEntry
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER, Translator
from aistack.i18n.web import PageLanguage, page_language
from aistack.troubleshooting.guide import (
    OPERATIONS,
    describe_unreachable,
    run_diagnosis,
)
from aistack.web.access import screen_access
from aistack.web.authentication import (
    ADMIN,
    ADMIN_ACTION,
    current_profile,
    current_session,
)
from aistack.web.decided import decided_indicator
from aistack.web.exposure import PUBLIC
from aistack.web.templating import templates

PREFIX = "/boot-check"
# How many of the latest changes the page lists.
HISTORY_SHOWN = 40
STATE_PATH = "/boot-state"

router = APIRouter(dependencies=[PUBLIC, screen_access("boot-check")])
state_router = APIRouter(dependencies=[PUBLIC])


def _language(request: Request) -> PageLanguage:
    return page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )


@state_router.get(STATE_PATH, include_in_schema=False)
def state(request: Request) -> JSONResponse:
    """One pill for every host (CN5): the MSI and a Raspberry no longer draw
    one badge each — the strip shows the worst of the two, and `/boot-check/`
    still has the detail machine by machine."""

    if current_session(request) is None:
        return JSONResponse({})

    t = _language(request).t
    generated_dir = request.app.state.generated_dir
    now = datetime.now(timezone.utc)
    indicators = [
        (host, decided_indicator(generated_dir, shown, now) if host is None else shown)
        for host, shown in read_indicators(generated_dir)
    ]
    status, level, text, title = merged(t, indicators)

    return JSONResponse({"pills": [{"host": "", "level": level, "text": text, "title": title, "status": status}]})


def _stamp(value: str | None) -> str:
    return (value or "")[:16].replace("T", " ")


def _explanation_of(verdict: object, result: object) -> str:
    """The engine's words on an anomaly, when they still concern the control as it is now; empty otherwise."""

    for item in getattr(verdict, "explanations", ()):
        if (item.control, item.status, item.summary) == (result.control, result.status, result.summary):  # type: ignore[attr-defined]
            return item.text  # type: ignore[no-any-return]

    return ""


def _basis_of(verdict: object, result: object) -> tuple[str, ...]:
    """What the explanation of an anomaly rests on besides its sentence (O9): the containers whose log lines were read."""

    for item in getattr(verdict, "explanations", ()):
        if (item.control, item.status, item.summary) == (result.control, result.status, result.summary):  # type: ignore[attr-defined]
            return item.basis  # type: ignore[no-any-return]

    return ()


def _choice(t: Translator, verdict: object) -> str:
    """Who chose the extra controls: the engine (and what it said) or the rules; empty when nothing was to choose."""

    if verdict is None or not getattr(verdict, "circumstances", ()) or not getattr(verdict, "chosen_by", ""):
        return ""

    if verdict.chosen_by == "engine":  # type: ignore[attr-defined]
        return t("boot_check.choice.engine", reason=verdict.choice_reason or t("boot_check.choice.no_reason"))  # type: ignore[attr-defined]

    return t("boot_check.choice.rules")


# CN7 — the "Demander à l'IA" button, admin only, one per control in anomaly.
CALLER = "boot_check.detail"


def _sessions(request: Request) -> dict[str, dict[str, object]]:
    sessions: dict[str, dict[str, object]] = request.app.state.boot_check_sessions
    return sessions


def _session_key(subject: str, host: str, control: str) -> str:
    return f"{subject}:{host}:{control}"


def _control_finding(host: str, result: object) -> RuntimeFinding:
    """The control in anomaly, as a `RuntimeFinding` for the AI Runtime — the same shape
    `_backup_finding` in `simple_console.py` builds for the whole verdict, here for one
    named control instead."""

    lines = [result.summary, *result.details[:8]]  # type: ignore[attr-defined]
    return RuntimeFinding(
        subject=f"boot_checks:{host}:{result.control}",  # type: ignore[attr-defined]
        signature="ADR-0032/boot_checks",
        interpretation=result.summary,  # type: ignore[attr-defined]
        remediation="vérifie l'état de ce contrôle du matin",
        confidence=result.status,  # type: ignore[attr-defined]
        grounding="boot checks",
        evidence=tuple(MatchedLine(LogEntry(offset=index, text=line)) for index, line in enumerate(lines) if line),
    )


def _ai_row(t: Translator, request: Request, host: str, control: str) -> dict[str, object]:
    """The admin-only button state for one control: already asked, still pending, or the
    three opinions once they arrive — same shape as `simple_console._item`'s `opinions`."""

    person = current_session(request)
    subject = person.subject if person is not None else ""
    session = _sessions(request).get(_session_key(subject, host, control))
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
                # Built at runtime like `label` above (control/status): the key's
                # suffix is one of `OPERATIONS`, checked by its own test, not the
                # generic "every key a screen asks for" scan.
                "label": t(f"boot_check.ai.label.{operation}"),
                "answer": answer,
                "unreachable": unreachable,
            }
        )

    return {
        "asked": bool(session and session.get("asked")),
        "pending": bool(session and session.get("asked")) and len(answers) < len(OPERATIONS),  # type: ignore[arg-type]
        "opinions": opinions,
    }


# The one entry the actions catalogue has today (level 2 of the autonomy
# axis): restarting a unit this page already lists as failed.
RESTARTABLE_CONTROL = "failed_units"
# An action's own outcome, drawn with the same badge classes as a control's
# status (the template knows no others): "ok" is the only good outcome, a
# "timeout" is a "warning" (no answer yet, not necessarily a failure),
# everything else reads as "critical".
ACTION_BADGE = {"ok": "ok", "timeout": "warning", "refused": "critical", "error": "critical"}


def _action_key(host: str, unit: str) -> str:
    return f"{host}:{unit}"


def _restart_units(t: Translator, request: Request, host: str, result: object) -> list[dict[str, object]] | None:
    """The catalogue's one action today, one row per unit this page already lists as
    failed (`CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`): a
    button the code — never the AI — decided to offer, and the outcome of the last
    time it was pressed in this process's lifetime, if any."""

    if result.control != RESTARTABLE_CONTROL:  # type: ignore[attr-defined]
        return None

    actions: dict[str, object] = request.app.state.boot_check_actions
    found = []

    for name in result.details:  # type: ignore[attr-defined]
        last = actions.get(_action_key(host, name))
        found.append(
            {
                "unit": name,
                "last_status_label": t(f"boot_check.actions.status.{last.status}") if last else "",  # type: ignore[attr-defined]
                "last_detail": last.detail if last else "",  # type: ignore[attr-defined]
            }
        )

    return found


def _section(t: Translator, host: str | None, generated_dir: Path, now: datetime, request: Request, admin: bool) -> dict[str, object]:
    """One machine's part of the page: its verdict, its controls, its incidents."""

    verdict = read_verdict(generated_dir, host)
    shown = read_indicator(generated_dir, now, host)
    journal = read_history(generated_dir, host)
    rows = [
        {
            "control": result.control,
            "label": t(f"boot_check.control.{result.control}"),
            "status": result.status,
            "status_label": t(f"boot_check.status.{result.status}"),
            "summary": say(t, result.summary),
            "details": tuple(say(t, detail) for detail in result.details),
            "extra": result.control in (verdict.extra if verdict else ()),
            "explanation": _explanation_of(verdict, result),
            "basis": tuple(say(t, line) for line in _basis_of(verdict, result)),
            "since": _stamp(open_since(journal, result.control)) if result.status in ANOMALIES else "",
            "ai": _ai_row(t, request, host or "", result.control) if admin and result.status in ANOMALIES else None,
            "restart": _restart_units(t, request, host or "", result) if admin and result.status in ANOMALIES else None,
        }
        for result in (verdict.results if verdict else ())
    ]
    incidents = [
        {
            "label": t(f"boot_check.control.{item.control}"),
            "summary": say(t, item.summary),
            "open": item.resolved_at is None,
            "first": _stamp(item.first_seen),
            "last": _stamp(item.resolved_at),
            "before": None if item.before is None else tuple(say(t, line) for line in item.before),
        }
        for item in (verdict.incidents if verdict else ())
    ]

    state_rows = [
        {
            "at": event.at,
            "label": t(f"boot_check.control.{event.control}"),
            "status": event.status,
            "status_label": t(f"boot_check.status.{event.status}"),
            "summary": say(t, event.summary),
            "details": tuple(say(t, detail) for detail in event.details),
        }
        for event in journal
    ]
    action_rows = [
        {
            "at": event.at,
            "label": t("boot_check.actions.history_label"),
            "status": ACTION_BADGE.get(event.status, "unknown"),
            "status_label": t(f"boot_check.actions.status.{event.status}"),
            "summary": t("boot_check.actions.summary", unit=event.unit, by=event.requested_by)
            + (f" — {event.detail}" if event.detail else ""),
            "details": (),
        }
        for event in read_action_history(generated_dir, host)
    ]
    # Both journals are "at"-sorted strings (ISO 8601, UTC): a plain string
    # sort interleaves them correctly without parsing either back into a
    # datetime.
    history = [
        {**item, "at": _stamp(item["at"])}  # type: ignore[arg-type]
        for item in sorted(state_rows + action_rows, key=lambda item: str(item["at"]), reverse=True)[:HISTORY_SHOWN]
    ]

    return {
        "host": host,
        "history": history,
        "verdict": verdict,
        "shown": shown,
        "level": LEVELS.get(shown.status, "not-instrumented"),
        "elapsed": elapsed(t, shown.elapsed_seconds) if shown.elapsed_seconds is not None else "",
        "rows": rows,
        "circumstances": [t(f"boot_check.circumstance.{item}") for item in (verdict.circumstances if verdict else ())],
        "choice": _choice(t, verdict),
        "incidents": incidents,
        "has_skipped": any(row["status"] == "skipped" for row in rows),
        "booted_at": _stamp(verdict.booted_at) if verdict else "",
        "checked_at": _stamp(verdict.checked_at) if verdict else "",
    }


def _quality(t: Translator, generated_dir: Path, verdict: Verdict | None, now: datetime) -> list[str]:
    """How AIStack itself is doing (O10), in sentences: the engine's calls, the anomalies left without words, the last pass."""

    from aistack.tasks.boot_check import DEFAULT_DEFINITION

    try:
        definition = load_boot_checks_yaml(DEFAULT_DEFINITION)
        days, minimum = definition.quality_days, definition.quality_min_calls
    except Exception:  # an unreadable declaration is not a reason to hide the page
        days, minimum = 7, 5

    seen = read_quality(call_journal.read(generated_dir / "ai-calls", 5000), now, days, minimum)
    lines = []

    if seen.enough:
        lines.append(t("boot_check.quality.engine", answered=seen.answered, calls=seen.calls, days=days, median=seen.median, slowest=seen.slowest))
    else:
        lines.append(t("boot_check.quality.too_few", calls=seen.calls, days=days, minimum=minimum))

    if verdict is not None and verdict.anomalies:
        left = unexplained(verdict.explanations)
        lines.append(t("boot_check.quality.unexplained", n=left) if left else t("boot_check.quality.explained"))

    took = verdict.took if verdict is not None else None
    lines.append(t("boot_check.quality.took", seconds=took) if took is not None else t("boot_check.quality.took_unknown"))

    counts = pertinence_counts(generated_dir / "ai-reasoning")
    judged = sum(counts.values())
    if judged:
        rate = round(100 * counts[RELEVANT] / judged)
        lines.append(t("boot_check.quality.pertinence", relevant=counts[RELEVANT], judged=judged, rate=rate))
    else:
        lines.append(t("boot_check.quality.pertinence_none"))

    return lines


@router.get("", response_class=HTMLResponse, include_in_schema=False)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(request: Request) -> Response:
    language = _language(request)
    now = datetime.now(timezone.utc)
    generated_dir = request.app.state.generated_dir
    admin = current_profile(request) == ADMIN
    sections = [_section(language.t, host, generated_dir, now, request, admin) for host in (None, *companions(generated_dir))]
    quality = _quality(language.t, generated_dir, read_verdict(generated_dir), now)
    context: dict[str, object] = {
        "base": PREFIX,
        "sections": sections,
        "quality": quality,
        "is_admin": admin,
        **language.context(),
    }
    response = templates.TemplateResponse(request=request, name="boot_check/index.html", context=context)

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


@router.post("/ask/{control}", include_in_schema=False, dependencies=[ADMIN_ACTION])
def ask(request: Request, control: str, host: str = Form("")) -> RedirectResponse:
    """Ask the AI Runtime about one control in anomaly, in the background, once per session
    (CN7). `host` is the empty string for the primary machine, a companion's name otherwise
    — same convention as every other function here (`read_verdict`, `_section`)."""

    anchor = f"#{host}" if host else ""
    target = RedirectResponse(f"{PREFIX}/{anchor}", status_code=303)

    generated_dir = request.app.state.generated_dir
    verdict = read_verdict(generated_dir, host or None)
    if verdict is None:
        return target

    result = next((item for item in verdict.results if item.control == control and item.status in ANOMALIES), None)
    if result is None:
        return target

    person = current_session(request)
    subject = person.subject if person is not None else ""
    key = _session_key(subject, host, control)
    sessions = _sessions(request)
    session = sessions.get(key)
    if session is not None and session.get("asked"):
        return target

    session = {"answers": {}, "asked": True}
    sessions[key] = session
    finding = _control_finding(host, result)
    history = generated_dir / "ai-reasoning"
    ask_ai = request.app.state.ask_boot_check_detail
    language = _language(request)

    def run() -> None:
        run_diagnosis(
            finding,
            language.lang,
            session["answers"],  # type: ignore[arg-type]
            ask_ai,
            lambda found, done: record_ai_reasoning(found, done, history),
            context=finding.evidence_text(),
        )

    request.app.state.run_in_background(run)
    return target


@router.post("/apply/{control}", include_in_schema=False, dependencies=[ADMIN_ACTION])
def apply(request: Request, control: str, unit: str = Form(...), host: str = Form("")) -> RedirectResponse:
    """Execute the one entry of the actions catalogue today (level 2 of the autonomy
    axis, `CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`): restart
    a systemd unit this page already shows as failed. `control` must be
    `failed_units` and `unit` one of the names this page is currently showing — the
    code decides what may run, never the form; `aistack-boot-actions`, the host's own
    root unit, revalidates the unit again, fresh, before touching anything."""

    anchor = f"#{host}" if host else ""
    target = RedirectResponse(f"{PREFIX}/{anchor}", status_code=303)

    if control != RESTARTABLE_CONTROL:
        return target

    generated_dir = request.app.state.generated_dir
    verdict = read_verdict(generated_dir, host or None)
    if verdict is None:
        return target

    result = next((item for item in verdict.results if item.control == control and item.status in ANOMALIES), None)
    if result is None or unit not in result.details:
        return target

    person = current_session(request)
    requested_by = person.subject if person is not None else ""
    outcome = request_restart_unit(generated_dir, unit, requested_by)

    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record_action(generated_dir, host or None, ActionEvent(at, unit, requested_by, outcome.status, outcome.detail))
    request.app.state.boot_check_actions[_action_key(host, unit)] = outcome

    return target


# Injected before `</body>` for a signed-in person, after the badges' script:
# on a page with the strip's indicator it asks `/boot-state` and says how the
# start is going, elsewhere it does nothing. The console page itself stays
# script-free, and keeps its static label when nobody is signed in.
#
# CN5: `/boot-state` now answers with a single merged pill (the worst host
# wins), so this no longer appends one badge per host — `/boot-check/` is
# where the per-host detail lives.
SNIPPET = """<script>
(function () {
  var mark = document.getElementById("boot-indicator");
  if (!mark || !window.fetch) { return; }
  fetch("/boot-state" + window.location.search, { credentials: "same-origin", headers: { "Accept": "application/json" } })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .then(function (found) {
      var pills = found && found.pills;
      if (!pills || !pills.length) { return; }
      var pill = pills[0];
      mark.textContent = pill.text;
      mark.className = "domain-badge badge-" + pill.level;
      mark.title = pill.title;
    })
    .catch(function () {});
})();
</script>
"""
