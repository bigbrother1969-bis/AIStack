"""La console simplifiée pour l'utilisateur non-admin (ADR-0033).

CN0 n'était qu'un squelette ; CN1 y a mis la maquette (variante C) avec
des valeurs figées. CN2 a branché les quatre jauges sur des signaux
réels déjà calculés ailleurs dans AIStack — cet écran n'invente aucun
nouveau calcul de santé, il les restitue sous une forme simplifiée, à
chaque chargement de page :

- Sécurité : les constats du Cybersecurity Manager
  (`aistack.web.pending.security_attention`, ADR-0028).
- Sauvegardes : l'indicateur des contrôles du matin
  (`aistack.boot_checks.screen.read_indicator`, ADR-0032).
- Espace disque : les constats de stockage du cockpit santé
  (`aistack.tasks.boot_check.cockpit_readings`, premier élément —
  OPS-0005 ; décidé le 2026-11-28 par AskUserQuestion après lecture du
  dépôt, le découpage disait à tort « Inventaire Docker / hôtes »,
  module qui n'existe pas tel quel).
- Mises à jour : l'état des propositions déjà gouvernées par le quai
  (`aistack.dock.proposals.all_proposals`, ADR-0019) — décidé le
  2026-11-28 par AskUserQuestion : pas de vérification live
  (`aistack.dock.candidates.inspect_all`), qui appellerait le registre
  d'images par le réseau à chaque chargement de cet écran non-admin ;
  le découpage disait à tort « Cockpit santé », qui ne porte aucun
  domaine « mises à jour ».

CN3 garde le lien « Mode avancé » par le profil de session : affiché
côté serveur seulement pour un profil `admin` (jamais seulement côté
affichage — ce que l'écran envoie ne change pas selon ce qu'un
visiteur pourrait cacher ou révéler côté client), en s'appuyant sur
`aistack.web.authentication.current_profile`, déjà livré par GP1.

CN4 branche le bouton « Demander à l'IA » sur une vraie capacité, pour
les trois domaines qui n'ont pas déjà un écran dédié à la décision
(sécurité, sauvegardes, espace disque) — jamais une exécution directe,
toujours une proposition affichée (ADR-0033, décisions du 2026-11-28
par AskUserQuestion) :

- Le pire constat de chaque domaine devient un `RuntimeFinding`, puis
  les trois opérations de l'AI Runtime (`reason`/`explain`/`recommend`,
  `aistack.troubleshooting.guide.run_diagnosis`) tournent en tâche de
  fond, routées par `ai_policy.yml` (caller `simple_console`,
  `external_allowed` — l'AI-Engine Manager choisit, contrairement à la
  page Sécurité qui reste verrouillée à l'interne) et enregistrées
  dans `ai-reasoning/` comme pour `/security`/`/troubleshooting`.
- Pour « Mises à jour », le bouton devient un lien vers `/dock/` :
  ses propositions sont déjà réellement gouvernées là (ADR-0019), un
  second appel IA n'y ajouterait rien.
- Aucun nouvel objet à statuts (proposé/validé/rejeté) : rien n'exécute
  automatiquement une suggestion de sécurité, de sauvegarde ou
  d'espace disque — lire la suggestion, puis agir à la main (ou
  demander à un proche), *est* la validation. Un geste réservé au
  profil `user` : cet écran reste `SIGNED_IN_ONLY`, jamais
  `ADMIN_ACTION` — l'axe directif veut justement qu'un utilisateur
  lambda s'en sorte seul (`CADRAGE-2026-11-26-axe-directif-remplacer-l-admin.md`).

M1 (ADR-0037) y ajoute les décisions sur les constats : sous le pire constat
visible de chaque jauge, mettre de côté (1, 7 ou 30 jours), « c'est fait », et
« c'est voulu » pour un administrateur (avec une raison). Ce qui est mis de côté
sort de la jauge ; ça revient si le constat s'aggrave. Sans décision, rien ne
change. La page « mis de côté » liste les décisions en cours et les reprend.
"""

from __future__ import annotations

import math
import socket
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from aistack.access import ADVANCED as ADVANCED_PROFILE
from aistack.access.home import diagnostic_screens
from aistack.ai_runtime.operations import split_intent
from aistack.ai_runtime.reasoning_history import record_ai_reasoning
from aistack.boot_checks.controls import ANOMALIES
from aistack.boot_checks.definition import CRITICAL
from aistack.boot_checks.screen import LEVELS as BOOT_CHECK_LEVELS
from aistack.boot_checks.screen import read_indicator
from aistack.boot_checks.state import read_verdict
from aistack.contracts.runtime_finding import MatchedLine, RuntimeFinding
from aistack.contracts.runtime_observation import LogEntry
from aistack.decisions import decision as decision_rules
from aistack.decisions import store as decision_store
from aistack.dock.proposals import FAILED, PROPOSED, RUNNING, VALIDATED, all_proposals
from aistack.health.domains import storage_domain
from aistack.i18n import LANGUAGE_COOKIE, LANGUAGE_PARAMETER
from aistack.i18n.web import page_language
from aistack.security import screen as security_screen
from aistack.security import series as security_series
from aistack.security import window as security_window
from aistack.security.findings import FIX, URGENT
from aistack.security.yaml import load_security_yaml
from aistack.tasks.boot_check import cockpit_readings
from aistack.troubleshooting.guide import (
    OPERATIONS,
    describe_unreachable,
    run_diagnosis,
)
from aistack.vigil.notify import read_state
from aistack.web.access import access_table, screen_access
from aistack.web.authentication import (
    ADMIN,
    USER_ACTION,
    current_profile,
    current_session,
)
from aistack.web.exposure import PUBLIC
from aistack.web.frame import banner_html, disks_html, frame_context
from aistack.web.home import card as home_card
from aistack.web.home import lan_only_prefixes, on_lan
from aistack.web.pending import security_attention
from aistack.web.security import DEFINITION as SECURITY_DEFINITION
from aistack.web.simple_decisions import (
    CRITICAL_RANK,
    FIX_RANK,
    URGENT_RANK,
    Entry,
    active,
    all_entries,
    boot_entries,
    boot_ref,
    entry_states,
    security_entries,
    security_ref,
    set_aside_refs,
    shown_entries,
    storage_entries,
    storage_ref,
)
from aistack.web.templating import templates

PREFIX = "/simple"

# Like Architecture and the Health cockpit (ADR-0014 § 5), not like the
# bare console: this screen shows the same infrastructure status
# (security, backups, disk, updates), so it needs a session too.
router = APIRouter(dependencies=[PUBLIC, screen_access("simple")])

# The domains whose button asks the AI Runtime (CN4); "updates" is not
# one of them — it links to the dock instead (see module docstring).
SECURITY, BACKUPS, STORAGE, UPDATES = "security", "backups", "storage", "updates"
AI_DOMAINS = (SECURITY, BACKUPS, STORAGE)
_RADIUS = 54
_CIRCUMFERENCE = 2 * math.pi * _RADIUS
_GREEN = "#2E7D32"
_AMBER = "#F59E0B"
_GREY = "#6B7280"
_AMBER_TEXT = "#B45309"

# A proposal not yet settled, read from `aistack.dock.proposals`: still on the dock.
_PENDING_PROPOSAL = (PROPOSED, VALIDATED, RUNNING)


@dataclass(frozen=True)
class _Gauge:
    domain: str
    label: str
    value: int
    status_text: str
    has_issue: bool = False
    # Nothing was measured (no provider, no declaration): neither green nor
    # amber would be honest, so this draws its own, neutral, grey state.
    not_measured: bool = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _security_gauge(generated_dir: Path) -> _Gauge:
    decisions = decision_store.read(generated_dir)
    if decisions:
        now = _now()
        entries = [entry for entry in security_entries(generated_dir, now) if not entry.held]
        kept = shown_entries(entries, SECURITY, decisions, now)
        if len(kept) < len(entries):  # something is set aside: count what is left
            if not kept:
                return _Gauge(SECURITY, "Sécurité", 100, "Protégée")
            worst = max(entry.rank for entry in kept)
            value = 15 if worst >= URGENT_RANK else 45 if worst >= FIX_RANK else 70
            return _Gauge(SECURITY, "Sécurité", value, f"{len(kept)} constat(s) à traiter", has_issue=True)

    found = security_attention(generated_dir)
    if found.level is None:
        return _Gauge(SECURITY, "Sécurité", 100, "Protégée")
    text = f"{found.count} constat(s) à traiter"
    if found.level == URGENT:
        return _Gauge(SECURITY, "Sécurité", 15, text, has_issue=True)
    if found.level == FIX:
        return _Gauge(SECURITY, "Sécurité", 45, text, has_issue=True)
    return _Gauge(SECURITY, "Sécurité", 70, text, has_issue=True)  # watch


def _backup_gauge(generated_dir: Path) -> _Gauge:
    shown = read_indicator(generated_dir)
    level = BOOT_CHECK_LEVELS.get(shown.status, "not-instrumented")
    if level == "not-instrumented":
        return _Gauge(BACKUPS, "Sauvegardes", 0, "Non mesuré", not_measured=True)
    decisions = decision_store.read(generated_dir)
    if decisions:
        entries = boot_entries(generated_dir, socket.gethostname())
        kept = shown_entries(entries, BACKUPS, decisions, _now())
        if len(kept) < len(entries):  # something is set aside: count what is left
            if not kept:
                return _Gauge(BACKUPS, "Sauvegardes", 100, "À jour")
            if any(entry.rank >= CRITICAL_RANK for entry in kept):
                return _Gauge(BACKUPS, "Sauvegardes", 20, f"{len(kept)} anomalie(s) à corriger", has_issue=True)
            return _Gauge(BACKUPS, "Sauvegardes", 55, f"{len(kept)} anomalie(s) à surveiller", has_issue=True)
    if level == "clean":
        return _Gauge(BACKUPS, "Sauvegardes", 100, "À jour")
    if level == "alert":
        return _Gauge(BACKUPS, "Sauvegardes", 20, f"{shown.anomalies} anomalie(s) à corriger", has_issue=True)
    return _Gauge(BACKUPS, "Sauvegardes", 55, f"{shown.anomalies} anomalie(s) à surveiller", has_issue=True)  # watch


def _storage_gauge(hostname: str, generated_dir: Path) -> _Gauge:
    storage = cockpit_readings(hostname)[0]  # (stockage, sauvegardes) : seul le premier concerne ce lot
    if not storage.instrumented:
        return _Gauge(STORAGE, "Espace disque", 0, "Non mesuré", not_measured=True)
    decisions = decision_store.read(generated_dir)
    if decisions:
        entries = storage_entries(hostname)
        kept = shown_entries(entries, STORAGE, decisions, _now())
        if len(kept) < len(entries):  # something is set aside: count what is left
            if not kept:
                return _Gauge(STORAGE, "Espace disque", 100, "Suffisant")
            return _Gauge(STORAGE, "Espace disque", 50, f"{len(kept)} volume(s) à surveiller", has_issue=True)
    if storage.findings == 0:
        return _Gauge(STORAGE, "Espace disque", 100, "Suffisant")
    return _Gauge(STORAGE, "Espace disque", 50, f"{storage.findings} volume(s) à surveiller", has_issue=True)


def _updates_gauge(generated_dir: Path) -> _Gauge:
    latest_by_service: dict[str, str] = {}
    for proposal in all_proposals(generated_dir):  # déjà du plus récent au plus ancien
        latest_by_service.setdefault(proposal.service, proposal.status)

    statuses = latest_by_service.values()
    if any(status == FAILED for status in statuses):
        return _Gauge(UPDATES, "Mises à jour", 30, "Une mise à jour a échoué", has_issue=True)
    if any(status in _PENDING_PROPOSAL for status in statuses):
        return _Gauge(UPDATES, "Mises à jour", 60, "Une mise à jour attend une décision", has_issue=True)
    return _Gauge(UPDATES, "Mises à jour", 100, "À jour")


def _gauges(request: Request) -> tuple[_Gauge, ...]:
    generated_dir: Path = request.app.state.generated_dir
    hostname = socket.gethostname()
    return (
        _security_gauge(generated_dir),
        _backup_gauge(generated_dir),
        _storage_gauge(hostname, generated_dir),
        _updates_gauge(generated_dir),
    )


def _ring(value: int) -> str:
    filled = (value / 100) * _CIRCUMFERENCE
    remaining = _CIRCUMFERENCE - filled
    return f"{filled:.2f} {remaining:.2f}"


def _security_finding(request: Request, hidden: set[str]) -> RuntimeFinding | None:
    """The worst security finding to watch or worse, worst first (same ranking as `/security`)."""

    generated_dir: Path = request.app.state.generated_dir
    report = security_series.read_report(generated_dir)
    in_window = security_window.current(generated_dir, datetime.now(timezone.utc)) is not None
    watch_since = dict(read_state(generated_dir).watch_since)
    found = [row for row in security_screen.rows(report, in_window, watch_since) if security_ref(row.key) not in hidden]

    if not found:
        return None

    language = page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )
    return security_screen.runtime_finding(found[0], language.t)


def _backup_finding(request: Request, hidden: set[str]) -> RuntimeFinding | None:
    """The worst start-up-check anomaly — the same one `read_indicator` counts for the "Sauvegardes" gauge.

    Not scoped to one named control: the gauge itself (`_backup_gauge`, via
    `read_indicator`) reflects the whole verdict, every control of the
    morning checks together, so the finding asked about must be the same
    thing the gauge is complaining about, critical over warning (`overall`,
    `aistack.boot_checks.state`), not a single control that may be fine
    while others are not.
    """

    verdict = read_verdict(request.app.state.generated_dir)
    if verdict is None:
        return None

    host = socket.gethostname()
    anomalous = [
        item for item in verdict.results if item.status in ANOMALIES and boot_ref(host, item.control) not in hidden
    ]
    if not anomalous:
        return None

    result = next((item for item in anomalous if item.status == CRITICAL), anomalous[0])
    lines = [result.summary, *result.details[:8]]
    return RuntimeFinding(
        subject=f"boot_checks:{result.control}",
        signature="ADR-0032/boot_checks",
        interpretation=result.summary,
        remediation="vérifie l'état de ce contrôle du matin",
        confidence=result.status,
        grounding="boot checks",
        evidence=tuple(MatchedLine(LogEntry(offset=index, text=line)) for index, line in enumerate(lines) if line),
    )


def _storage_finding(hostname: str, hidden: set[str]) -> RuntimeFinding | None:
    """The worst storage finding (OPS-0005), read directly — `cockpit_readings` keeps only a count."""

    domain = storage_domain(hostname)
    kept = [found for found in domain.findings if storage_ref(domain.name, found) not in hidden]
    if not domain.instrumented or not kept:
        return None
    return kept[0]


def _hidden(request: Request) -> set[str]:
    """The findings a person set aside: the AI is never asked about them."""

    generated_dir: Path = request.app.state.generated_dir
    decisions = decision_store.read(generated_dir)
    if not decisions:
        return set()
    now = _now()
    return set_aside_refs(all_entries(generated_dir, socket.gethostname(), now), decisions, now)


def _finding_for(domain: str, request: Request) -> RuntimeFinding | None:
    hidden = _hidden(request)
    if domain == SECURITY:
        return _security_finding(request, hidden)
    if domain == BACKUPS:
        return _backup_finding(request, hidden)
    if domain == STORAGE:
        return _storage_finding(socket.gethostname(), hidden)
    return None


def _sessions(request: Request) -> dict[str, dict[str, Any]]:
    sessions: dict[str, dict[str, Any]] = request.app.state.simple_console_sessions
    return sessions


def _session_key(person: str, domain: str) -> str:
    return f"{person}:{domain}"


_INTENT_WORDS = {
    "likely": "L'IA pense que c'est probablement voulu.",
    "unlikely": "L'IA ne pense pas que ce soit voulu.",
    "unknown": "L'IA ne peut pas dire si c'est voulu.",
}


def _intent_key(person: str, domain: str) -> str:
    return f"{person}:{domain}:intent"


def _intent_of(request: Request, t: Any, domain: str, ref: str) -> dict[str, Any]:
    """What the AI said about whether this finding is wanted: asked, waiting, or its opinion (ADR-0037, M3)."""

    person = current_session(request)
    session = _sessions(request).get(_intent_key(person.subject if person else "", domain))

    if session is None or session.get("ref") != ref:
        return {"asked": False}

    answer = session.get("answer")

    if answer is None:
        return {"asked": True, "pending": True}

    if not answer.reachable:
        message_key, parameters = describe_unreachable(answer.unreachable_reason)
        return {"asked": True, "pending": False, "unreachable": t(message_key, **parameters)}

    verdict, detail = split_intent(answer.response)

    return {"asked": True, "pending": False, "verdict": verdict, "headline": _INTENT_WORDS[verdict], "detail": detail}


def _item(gauge: _Gauge, request: Request, t: Any, focus: Entry | None = None, due: bool = False) -> dict[str, Any]:
    perfect = gauge.value == 100 and not gauge.not_measured
    ring_color = _GREY if gauge.not_measured else (_AMBER if gauge.has_issue else _GREEN)
    person = current_session(request)
    key = _session_key(person.subject if person else "", gauge.domain)
    session = _sessions(request).get(key) if gauge.domain in AI_DOMAINS else None
    answers = session["answers"] if session else {}
    opinions = []
    for operation in OPERATIONS:
        answer = answers.get(operation)
        if answer is None:
            continue
        unreachable = ""
        if not answer.reachable:
            message_key, parameters = describe_unreachable(answer.unreachable_reason)
            unreachable = t(message_key, **parameters)
        opinions.append({"operation": operation, "answer": answer, "unreachable": unreachable})

    finding: dict[str, Any] | None = None
    if focus is not None and gauge.has_issue:
        is_admin = current_profile(request) == ADMIN
        finding = {"ref": focus.ref, "title": focus.title[:200], "can_accept": is_admin and focus.acceptable, "due": due}
        if finding["can_accept"] and gauge.domain in AI_DOMAINS:
            finding["intent"] = _intent_of(request, t, gauge.domain, focus.ref)

    return {
        "domain": gauge.domain,
        "finding": finding,
        "label": gauge.label,
        "dasharray": _ring(gauge.value),
        "ring_color": ring_color,
        "center_text": "?" if gauge.not_measured else ("✓" if perfect else f"{gauge.value}%"),
        "text_y": 88 if perfect or gauge.not_measured else 90,
        "text_size": 30 if perfect or gauge.not_measured else 26,
        "status_color": _AMBER_TEXT if gauge.has_issue else _GREY,
        "status_text": gauge.status_text,
        "show_button": gauge.has_issue,
        "is_update": gauge.domain == UPDATES,
        "asked": bool(session and session.get("asked")),
        "pending": bool(session and session.get("asked")) and len(answers) < len(OPERATIONS),
        "opinions": opinions,
    }


def _frame_context(request: Request, language: Any) -> dict[str, Any]:
    """The console's left column and styles, the disks on every console, the health banner on the advanced one (B5b)."""

    advanced = current_profile(request) == ADVANCED_PROFILE

    return {
        **frame_context(request, language),
        "disks_html": disks_html(request, language),
        "banner_html": banner_html(request, language) if advanced else "",
    }


def _diagnostic_cards(request: Request, t: Any) -> list[dict[str, str]]:
    """The read-and-diagnose cards offered under the gauges to an advanced person (ADR-0038, B5); none for anyone else."""

    if current_profile(request) != ADVANCED_PROFILE:
        return []

    screens = diagnostic_screens(access_table(request), ADVANCED_PROFILE, lan_only_prefixes(request), on_lan(request))

    return [home_card(row, t) for row in screens]


def _index(request: Request) -> HTMLResponse:
    gauges = _gauges(request)
    language = page_language(
        request.query_params.get(LANGUAGE_PARAMETER),
        request.cookies.get(LANGUAGE_COOKIE),
        request.app.state.languages,
    )
    generated_dir: Path = request.app.state.generated_dir
    now = _now()
    decisions = decision_store.read(generated_dir)
    entries = all_entries(generated_dir, socket.gethostname(), now)
    states = entry_states(entries, decisions, now)
    items: list[dict[str, Any]] = []
    for gauge in gauges:
        focus = next(iter(shown_entries(entries, gauge.domain, decisions, now)), None)
        due = focus is not None and states[focus.ref] == decision_rules.DUE
        items.append(_item(gauge, request, language.t, focus, due))
    headline = (
        "Un point mérite votre attention — l'IA peut s'en charger."
        if any(gauge.has_issue for gauge in gauges)
        else "Tout est vert : rien à faire aujourd'hui."
    )
    response = templates.TemplateResponse(
        request=request,
        name="simple_console/index.html",
        context={
            "items": items,
            "headline": headline,
            "diagnostic": _diagnostic_cards(request, language.t),
            "diagnostic_title": language.t("access.category.diagnostic"),
            **_frame_context(request, language),
            "is_admin": current_profile(request) == ADMIN,
            "set_aside_count": len(active(decisions, now)),
            "pending_any": any(
                item["pending"] or bool(item["finding"] and item["finding"].get("intent", {}).get("pending"))
                for item in items
            ),
            "opinion_labels": {"reason": "Pourquoi", "explain": "En clair", "recommend": "Ce que tu pourrais faire"},
        },
    )

    if language.cookie is not None:
        response.headers.append("set-cookie", language.cookie)

    return response


@router.post("/ask/{domain}", include_in_schema=False, dependencies=[USER_ACTION])
def ask(request: Request, domain: str) -> RedirectResponse:
    """Ask the AI Runtime about the worst finding of one domain, in the background, once per session."""

    target = RedirectResponse(PREFIX + "/", status_code=303)

    if domain not in AI_DOMAINS:
        return target

    person = current_session(request)
    subject = person.subject if person is not None else ""
    key = _session_key(subject, domain)
    sessions = _sessions(request)
    session = sessions.get(key)
    if session is not None and session.get("asked"):
        return target

    finding = _finding_for(domain, request)
    if finding is None:
        return target

    session = {"answers": {}, "asked": True}
    sessions[key] = session
    history = request.app.state.generated_dir / "ai-reasoning"
    ask_ai = request.app.state.ask_simple_console

    def run() -> None:
        run_diagnosis(
            finding,
            "fr",
            session["answers"],
            ask_ai,
            lambda found, done: record_ai_reasoning(found, done, history),
            context=finding.evidence_text(),
        )

    request.app.state.run_in_background(run)
    return target


@router.post("/intent/{domain}", include_in_schema=False, dependencies=[USER_ACTION])
def intent(request: Request, domain: str, ref: str = Form("")) -> RedirectResponse:
    """Ask the AI whether the finding of this gauge looks wanted, in the background, once per finding (ADR-0037, M3).

    An opinion shown beside the finding, never a decision. Only for what an administrator could call wanted,
    so the question leaves the house for nothing else; the browser sends the reference, the server checks that
    it is the finding the gauge shows now.
    """

    target = RedirectResponse(PREFIX + "/", status_code=303)

    if domain not in AI_DOMAINS:
        return target

    if current_profile(request) != ADMIN:
        raise HTTPException(status_code=403)

    generated_dir: Path = request.app.state.generated_dir
    now = _now()
    decisions = decision_store.read(generated_dir)
    entries = all_entries(generated_dir, socket.gethostname(), now)
    focus = next(iter(shown_entries(entries, domain, decisions, now)), None)
    if focus is None or focus.ref != ref or not focus.acceptable:
        return target

    person = current_session(request)
    key = _intent_key(person.subject if person is not None else "", domain)
    sessions = _sessions(request)
    session = sessions.get(key)
    if session is not None and session.get("ref") == ref:
        return target

    finding = _finding_for(domain, request)
    if finding is None:
        return target

    session = {"ref": ref, "answer": None}
    sessions[key] = session
    ask_ai = request.app.state.ask_simple_console

    def run() -> None:
        session["answer"] = ask_ai(finding, "intent", "fr", finding.evidence_text())

    request.app.state.run_in_background(run)
    return target


_PORT_KINDS = ("sensitive", "critical")
_PORT_FINDINGS = ("security:exposure.undeclared_on_all_interfaces", "security:exposure.reachable_from_anywhere")


def _declared_line(ref: str, reason: str = "") -> str:
    """The `declared_ports` line that would make a wanted port a declared one (ADR-0037 § 7); "" for any other finding.

    Only shown, never written: declaring a port as expected is a declaration of its own (`security.yml`), not
    a side effect of a click. The reason the administrator gave is proposed as the purpose of the port.
    """

    parts = ref.split(".")

    if len(parts) == 4 and parts[0] == "security:exposure" and parts[1] in _PORT_KINDS and parts[2] in ("tcp", "udp") and parts[3].isdigit():
        port = parts[3]
    elif ref in _PORT_FINDINGS:
        port = "<port>"
    else:
        return ""

    purpose = (reason.strip() or "à préciser").replace("\\", "\\\\").replace('"', '\\"')

    return f'declared_ports:\n  {port}: "{purpose}"'


templates.env.filters["declared_line"] = _declared_line

_SNOOZE = {"snooze1": 1, "snooze7": 7, "snooze30": 30}


@router.post("/decide/{domain}", include_in_schema=False, dependencies=[USER_ACTION])
def decide(
    request: Request,
    domain: str,
    ref: str = Form(""),
    action: str = Form(""),
    reason: str = Form(""),
) -> RedirectResponse:
    """Set the finding of a gauge aside, or say it is done, or wanted (ADR-0037).

    What the browser sends is never trusted: the finding must be one the gauge of this
    domain has now, and its rank and whether it may be accepted are worked out here.
    Accepting is for an administrator; a finding too grave to be wanted only sets aside.
    """

    target = RedirectResponse(PREFIX + "/", status_code=303)

    if domain not in AI_DOMAINS:
        return target

    if action == "accept" and current_profile(request) != ADMIN:
        raise HTTPException(status_code=403)

    generated_dir: Path = request.app.state.generated_dir
    now = _now()
    entry = next(
        (found for found in all_entries(generated_dir, socket.gethostname(), now) if found.domain == domain and found.ref == ref),
        None,
    )
    if entry is None:
        return target

    person = current_session(request)
    by = person.subject if person is not None else ""

    try:
        if action in _SNOOZE:
            made = decision_rules.snooze(entry.ref, entry.rank, _SNOOZE[action], by, now)
        elif action == "done":
            made = decision_rules.done(entry.ref, entry.rank, by, now)
        elif action == "accept":
            made = decision_rules.accept(entry.ref, entry.rank, reason[:200], by, now, entry.acceptable)
        else:
            return target
    except ValueError:  # no reason, or too grave to be accepted: nothing is recorded
        return target

    decision_store.record(generated_dir, made)
    return target


@router.post("/withdraw", include_in_schema=False, dependencies=[USER_ACTION])
def withdraw(request: Request, ref: str = Form("")) -> RedirectResponse:
    """Take a decision back: the finding is shown again. A decision of "wanted" is taken back by an administrator."""

    generated_dir: Path = request.app.state.generated_dir
    found = decision_store.read(generated_dir).get(ref)

    if found is not None and found.kind == decision_rules.ACCEPT and current_profile(request) != ADMIN:
        raise HTTPException(status_code=403)

    person = current_session(request)
    decision_store.withdraw(generated_dir, ref, person.subject if person is not None else "", _now())
    return RedirectResponse(PREFIX + "/set-aside/", status_code=303)


def _when(moment: datetime, zone: tzinfo) -> str:
    return moment.astimezone(zone).strftime("%d/%m/%Y à %H:%M")


def _set_aside(request: Request) -> HTMLResponse:
    generated_dir: Path = request.app.state.generated_dir
    now = _now()
    decisions = decision_store.read(generated_dir)
    titles = {entry.ref: entry.title for entry in all_entries(generated_dir, socket.gethostname(), now)}
    is_admin = current_profile(request) == ADMIN
    zone = security_window.zone(load_security_yaml(SECURITY_DEFINITION).digest_timezone)
    rows = [
        {
            "ref": decision.ref,
            "title": titles.get(decision.ref, decision.ref),
            "kind": decision.kind,
            "until": _when(decision.until, zone),
            "reason": decision.reason,
            "review_due": decision.kind == decision_rules.ACCEPT and now >= decision.until,
            "can_withdraw": decision.kind != decision_rules.ACCEPT or is_admin,
        }
        for decision in active(decisions, now)
    ]
    return templates.TemplateResponse(request=request, name="simple_console/set_aside.html", context={"rows": rows})


# Both forms declared explicitly: `app.router.redirect_slashes` is off
# (`aistack.web.app.create_app`), so a screen must answer both itself.
router.add_api_route("", _index, methods=["GET", "HEAD"], include_in_schema=False)
router.add_api_route("/", _index, methods=["GET", "HEAD"], include_in_schema=False)
router.add_api_route("/set-aside", _set_aside, methods=["GET", "HEAD"], include_in_schema=False)
router.add_api_route("/set-aside/", _set_aside, methods=["GET", "HEAD"], include_in_schema=False)
