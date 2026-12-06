"""`/boot-check/` and `/boot-state` (ADR-0032, slice B3), and the strip's label in the console."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from aistack.boot_checks.controls import Result
from aistack.boot_checks.state import (
    Explanation,
    Incident,
    Verdict,
    read_verdict,
    write_verdict,
)
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.web.app import WebPaths, create_app
from tests.unit.web.test_api_keys_settings import LANGUAGES, LISTENERS
from tests.unit.web_signed_in import as_advanced, as_user, signed_in


def client(tmp_path: Path, port: int = 8186) -> TestClient:
    app = create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths())
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def write(tmp_path: Path, overall: str = "ok") -> None:
    now = datetime.now(timezone.utc)
    started = now.replace(microsecond=0).isoformat()
    results = (
        Result("mounts", "ok", "2 of 2 mounts present", ()),
        Result("containers", "warning", "1 expected container missing", ("olala",)),
        Result("ups", "skipped", "nothing declared", ()),
    )
    incident = Incident("containers", "warning", started, "1 expected container missing", None)
    write_verdict(tmp_path, Verdict(overall, 1 if overall != "ok" else 0, now.isoformat(), "b", started, results, (incident,)))


def test_the_state_is_empty_without_a_session_and_says_how_the_start_goes_with_one(tmp_path: Path) -> None:
    write(tmp_path)

    assert client(tmp_path).get("/boot-state").json() == {}

    found = signed_in(client(tmp_path)).get("/boot-state?lang=fr").json()["pills"][0]

    assert found["level"] == "clean" and found["status"] == "ok"
    assert found["text"].startswith("Démarrage : tout va bien depuis")


def test_without_a_verdict_the_state_is_not_judged_never_green(tmp_path: Path) -> None:
    found = signed_in(client(tmp_path)).get("/boot-state?lang=en").json()["pills"][0]

    assert (found["level"], found["status"], found["text"]) == ("not-instrumented", "unknown", "Start: not judged")


def test_an_anomaly_is_counted_in_the_strip(tmp_path: Path) -> None:
    write(tmp_path, "warning")

    assert signed_in(client(tmp_path)).get("/boot-state?lang=en").json()["pills"][0]["text"].startswith("Start: 1 to watch")


def test_the_page_lists_the_controls_the_names_and_the_incidents(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "Start-up checks" in page and "2 of 2 mounts present" in page
    assert "<code>olala</code>" in page and "still failing" in page
    assert "not checked" in page and "--suggest" in page


def test_the_page_without_a_verdict_says_so_and_is_public_to_a_signed_in_session(tmp_path: Path) -> None:
    """CN7: the page answers on both listeners now (`PUBLIC`), not `LAN_ONLY` any more —
    it refuses only a request with no session, same as every other `SIGNED_IN_ONLY` page."""

    assert "No verdict yet" in signed_in(client(tmp_path)).get("/boot-check/?lang=en").text
    # The public port, no session: a sign-in redirect, not a refused/missing route.
    assert client(tmp_path, port=8183).get("/boot-check/").status_code == 303
    # The public port, signed in: the page answers exactly as on the LAN port.
    assert "No verdict yet" in signed_in(client(tmp_path, port=8183)).get("/boot-check/?lang=en").text


def test_the_script_is_added_for_a_signed_in_page_only(tmp_path: Path) -> None:
    (tmp_path / "console.html").write_text('<html><body><a id="boot-indicator">x</a></body></html>', encoding="utf-8")

    assert "/boot-state" not in client(tmp_path).get("/console.html").text
    assert "/boot-state" in signed_in(client(tmp_path)).get("/console.html").text


# --------------------------------------------------------------------
# CN7 — the admin-only "Demander à l'IA" button, per control in anomaly.
# --------------------------------------------------------------------


class _Engine:
    """Records what it is asked, without ever leaving the test (CN7, same shape as CN4's)."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.asked: list[tuple[str, str]] = []
        self.contexts: list[str] = []

    def ask(self, finding: Any, operation: str, language: str, context: str = "") -> AIRuntimeAnswer:
        self.asked.append((operation, finding.subject))
        self.contexts.append(context)
        return AIRuntimeAnswer(
            operation=operation,
            subject=finding.subject,
            model="qwen-local",
            prompt="p",
            response=f"{operation} answer" if self.reachable else "",
            reachable=self.reachable,
            unreachable_reason="" if self.reachable else "Ollama did not answer within 60 seconds",
            language=language,
        )


def ai_client(tmp_path: Path, engine: _Engine | None = None, port: int = 8186) -> tuple[TestClient, _Engine]:
    engine = engine or _Engine()
    app = create_app(
        tmp_path,
        LISTENERS,
        LANGUAGES,
        WebPaths(),
        ask_boot_check_detail=engine.ask,
        run_in_background=lambda job: job(),
    )
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False), engine


def test_an_admin_sees_the_ai_button_on_an_anomalous_control_not_on_a_skipped_one(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    web, _ = ai_client(tmp_path)
    page = signed_in(web).get("/boot-check/?lang=en").text

    assert 'action="/boot-check/ask/containers"' in page
    # "ups" is skipped (nothing declared): no button, nothing to diagnose.
    assert 'action="/boot-check/ask/ups"' not in page
    # "mounts" passes: no button either.
    assert 'action="/boot-check/ask/mounts"' not in page


def test_a_non_admin_never_sees_the_ai_button(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    web, _ = ai_client(tmp_path)
    page = as_advanced(web).get("/boot-check/?lang=en").text

    assert "/ask/containers" not in page


def test_an_admin_asking_the_ai_about_a_control_shows_its_three_opinions(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    web, engine = ai_client(tmp_path)
    web = signed_in(web)

    reply = web.post("/boot-check/ask/containers", data={"host": ""})
    assert reply.status_code == 303

    body = web.get("/boot-check/?lang=en").text
    assert [operation for operation, _ in engine.asked] == ["reason", "explain", "recommend"]
    assert all(subject.startswith("boot_checks:") and subject.endswith(":containers") for _, subject in engine.asked)
    assert "reason answer" in body and "explain answer" in body and "recommend answer" in body
    # The three operation labels (a runtime-built catalog key, like `control`/`status`): all three exist.
    assert "Why" in body and "In plain words" in body and "What you could do" in body
    # The engine must receive the control's own detail line ("olala", the missing container),
    # not just the summary already in `interpretation` — otherwise it cannot name the specific fix.
    assert all("olala" in context for context in engine.contexts)
    # Asked once: a second click while answered does nothing new.
    assert web.post("/boot-check/ask/containers", data={"host": ""}).status_code == 303
    assert len(engine.asked) == 3


def test_a_non_admin_cannot_post_the_ask_route(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    web, engine = ai_client(tmp_path)

    assert as_user(web).post("/boot-check/ask/containers", data={"host": ""}).status_code == 403
    assert engine.asked == []


def test_asking_about_a_control_that_is_not_in_anomaly_does_nothing(tmp_path: Path) -> None:
    write(tmp_path, "warning")  # "mounts" passes, not an anomaly
    web, engine = ai_client(tmp_path)
    web = signed_in(web)

    assert web.post("/boot-check/ask/mounts", data={"host": ""}).status_code == 303
    assert engine.asked == []


def test_the_cartouche_has_the_static_label_that_links_to_the_page() -> None:
    from aistack.health.cockpit import HealthCockpit, HealthDomain
    from aistack.renderers.console.html import render_html
    from tests.unit.renderers.console.test_console_html import selection_ui_link

    document = render_html((selection_ui_link(),), cockpit=HealthCockpit(domains=(HealthDomain(name="Stockage", instrumented=True),)))

    assert 'id="boot-indicator"' in document and 'href="/boot-check/"' in document
    assert "Contrôles du démarrage" in document and "<script" not in document


def test_a_companion_merges_into_one_pill_naming_the_worst_host(tmp_path: Path) -> None:
    """CN5 : la MSI et le Raspberry ne tirent plus chacun leur pastille dans
    le bandeau — une seule, au pire des deux, nomme l'hôte en cause ; le
    détail par machine reste entier sur /boot-check/."""

    write(tmp_path)
    now = datetime.now(timezone.utc)
    started = (now.replace(microsecond=0)).isoformat()
    write_verdict(
        tmp_path,
        Verdict("critical", 1, now.isoformat(), "b2", started, (Result("reachable", "critical", "boot-facts.json is old", ()),), ()),
        "backup-host",
    )
    web = signed_in(client(tmp_path))
    pills = web.get("/boot-state?lang=en").json()["pills"]

    assert len(pills) == 1
    assert pills[0]["host"] == "" and pills[0]["level"] == "alert" and pills[0]["status"] == "critical"
    assert pills[0]["text"] == "Start: to fix (backup-host)"

    page = web.get("/boot-check/?lang=en").text

    assert 'id="backup-host"' in page and "Machine backup-host" in page and "boot-facts.json is old" in page
    assert "Reachable" in page


def test_the_merged_pill_names_every_host_tied_for_the_worst_level(tmp_path: Path) -> None:
    """Deux hôtes aussi mauvais l'un que l'autre sont tous les deux nommés,
    « cet hôte » désignant la machine principale."""

    write(tmp_path, "critical")
    now = datetime.now(timezone.utc)
    started = (now.replace(microsecond=0)).isoformat()
    write_verdict(
        tmp_path,
        Verdict("critical", 1, now.isoformat(), "b2", started, (Result("reachable", "critical", "boot-facts.json is old", ()),), ()),
        "backup-host",
    )
    pill = signed_in(client(tmp_path)).get("/boot-state?lang=fr").json()["pills"][0]

    assert pill["text"] == "Démarrage : à corriger (cet hôte, backup-host)"


def test_the_merged_pill_says_all_well_only_when_every_host_is(tmp_path: Path) -> None:
    write(tmp_path)
    now = datetime.now(timezone.utc)
    started = (now.replace(microsecond=0)).isoformat()
    write_verdict(
        tmp_path,
        Verdict("ok", 0, now.isoformat(), "b2", started, (Result("reachable", "ok", "reached", ()),), ()),
        "backup-host",
    )
    pill = signed_in(client(tmp_path)).get("/boot-state?lang=en").json()["pills"][0]

    assert pill["host"] == "" and pill["level"] == "clean" and pill["status"] == "ok"
    assert pill["text"] == "Start: all well on every host"
    assert "backup-host" in pill["title"] and pill["title"].count("\n") == 1


def test_the_page_says_the_circumstances_and_marks_the_extra_controls(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    started = now.replace(microsecond=0).isoformat()
    results = (Result("mounts", "ok", "2 of 2 mounts present"), Result("kernel_disk_errors", "ok", "no disk or file-system error in the kernel log since the start"))
    write_verdict(
        tmp_path,
        Verdict("ok", 0, now.isoformat(), "b", started, results, (), "", ("unclean_previous_stop",), ("kernel_disk_errors",)),
    )
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "Circumstances:" in page and "the previous stop was not clean" in page
    assert page.count("(extra)") == 1 and "Kernel disk errors" in page


def test_without_a_circumstance_the_page_says_the_base_controls_are_enough(tmp_path: Path) -> None:
    write(tmp_path)

    assert "none, the base controls are enough." in signed_in(client(tmp_path)).get("/boot-check/?lang=en").text


def test_the_page_shows_the_engine_s_words_under_the_anomaly_they_concern_and_only_then(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    verdict = read_verdict(tmp_path)
    assert verdict is not None
    said = Explanation("containers", "warning", "1 expected container missing", "Un conteneur attendu ne tourne pas.", "olala", "2026-11-26T09:00:00+00:00")
    stale = Explanation("containers", "warning", "2 expected containers missing", "Texte périmé.", "olala", "2026-11-26T09:00:00+00:00")

    write_verdict(tmp_path, replace(verdict, explanations=(stale, said)))
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=fr").text

    assert "Un conteneur attendu ne tourne pas." in page and "non vérifiée" in page and "Texte périmé" not in page

    write_verdict(tmp_path, replace(verdict, explanations=(replace(said, text=""),)))

    assert "non vérifiée" not in signed_in(client(tmp_path)).get("/boot-check/?lang=fr").text


def _call(directory: Path, at: datetime, seconds: float, reachable: bool = True) -> None:
    import json

    directory.mkdir(parents=True, exist_ok=True)
    line = {
        "at": at.isoformat(), "caller": "boot_checks", "operation": "explain", "language": "fr", "answered_by": "m",
        "reached_external": False, "reachable": reachable, "seconds": seconds,
    }

    with (directory / "ai-calls.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(line) + "\n")


def test_the_page_says_how_aistack_itself_is_doing_and_never_a_rate_from_a_few_calls(tmp_path: Path) -> None:
    write(tmp_path, "warning")
    now = datetime.now(timezone.utc)
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "own quality" in page and "too few to judge" in page and "duration not measured" in page
    assert "it changes no verdict" in page

    for index in range(5):
        _call(tmp_path / "ai-calls", now, 60.0 + index * 10, reachable=index != 4)

    verdict = read_verdict(tmp_path)
    assert verdict is not None
    write_verdict(tmp_path, replace(verdict, took=95.5, explanations=(Explanation("containers", "warning", "1 expected container missing", "", "", now.isoformat()),)))
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "4 answer(s) out of 5 call(s) in 7 days; median duration 80.0 s, the longest 100.0 s" in page
    assert "1 anomaly(ies) without an answer from the engine" in page and "Last pass: 95.5 s" in page


def test_the_page_shows_no_pertinence_judged_yet_with_an_empty_reasoning_history(tmp_path: Path) -> None:
    write(tmp_path, "warning")

    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "Pertinence of the answers: none judged yet." in page


def test_the_page_says_the_pertinence_rate_once_rounds_are_judged(tmp_path: Path) -> None:
    from aistack.ai_runtime.reasoning_history import (
        attach_evaluation,
        record_ai_reasoning,
    )
    from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
    from aistack.contracts.resource_reading import ContainerCpuReading
    from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding

    write(tmp_path, "warning")

    def finding(subject: str) -> RuntimeFinding:
        return RuntimeFinding(
            subject=subject, signature="OPS-0001/S-003", interpretation="…", remediation="…", confidence="high",
            grounding="…", evidence=(CitedReading(provider="docker", reading=ContainerCpuReading(container=subject, cpu_percent=1.0)),),
        )

    def answers(subject: str) -> tuple[AIRuntimeAnswer, ...]:
        return tuple(
            AIRuntimeAnswer(operation=operation, subject=subject, model="m", prompt="p", response="r", reachable=True)
            for operation in ("reason", "explain", "recommend")
        )

    output_dir = tmp_path / "ai-reasoning"
    record_ai_reasoning(finding("booklore_db"), answers("booklore_db"), output_dir=output_dir)
    record_ai_reasoning(finding("frigate"), answers("frigate"), output_dir=output_dir)
    attach_evaluation("booklore_db", {"verdict": "relevant", "detail": "", "reachable": True}, output_dir)
    attach_evaluation("frigate", {"verdict": "off_topic", "detail": "", "reachable": True}, output_dir)

    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "Pertinence of the answers: 1 of 2 judged relevant (50%)." in page


# --------------------------------------------------------------------
# Level 2 of the autonomy axis — the admin-only "Appliquer" button,
# restarting a unit the "failed_units" control already lists as failed
# (CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md).
# --------------------------------------------------------------------


def write_failed_unit(tmp_path: Path, unit: str = "recours-collecte.service") -> None:
    now = datetime.now(timezone.utc)
    started = now.replace(microsecond=0).isoformat()
    results = (Result("failed_units", "critical", "1 unit(s) failed", (unit,)),)
    write_verdict(tmp_path, Verdict("critical", 1, now.isoformat(), "b", started, results))


def test_an_admin_sees_the_apply_button_for_a_failed_unit(tmp_path: Path) -> None:
    write_failed_unit(tmp_path)
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert 'action="/boot-check/apply/failed_units"' in page
    assert 'name="unit" value="recours-collecte.service"' in page


def test_a_non_admin_never_sees_the_apply_button(tmp_path: Path) -> None:
    write_failed_unit(tmp_path)
    page = as_advanced(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "/boot-check/apply/" not in page


def test_no_apply_button_on_a_control_that_is_not_failed_units(tmp_path: Path) -> None:
    write(tmp_path, "warning")  # "containers" is in anomaly here, not "failed_units"
    page = signed_in(client(tmp_path)).get("/boot-check/?lang=en").text

    assert "/boot-check/apply/" not in page


def _apply_client(tmp_path: Path, outcome: object, port: int = 8186) -> tuple[TestClient, list[tuple[str, str]], Any, Any]:
    import aistack.web.boot_check as boot_check_module

    calls: list[tuple[str, str]] = []

    def fake_request_restart_unit(generated_dir: Path, unit: str, requested_by: str, **_kwargs: object) -> object:
        calls.append((unit, requested_by))
        return outcome

    return client(tmp_path, port), calls, fake_request_restart_unit, boot_check_module


def test_applying_restarts_the_unit_and_journals_the_outcome(tmp_path: Path, monkeypatch) -> None:
    from aistack.boot_checks.action_history import read_action_history
    from aistack.boot_checks.actions import ActionResult

    write_failed_unit(tmp_path)
    web, calls, fake, module = _apply_client(tmp_path, ActionResult("ok", ""))
    monkeypatch.setattr(module, "request_restart_unit", fake)
    web = signed_in(web)

    reply = web.post("/boot-check/apply/failed_units", data={"unit": "recours-collecte.service", "host": ""})

    assert reply.status_code == 303
    assert calls == [("recours-collecte.service", "sub-Tester")]

    history = read_action_history(tmp_path, None)
    assert len(history) == 1 and history[0].unit == "recours-collecte.service" and history[0].status == "ok"

    page = web.get("/boot-check/?lang=en").text
    assert "Action executed" in page and "recours-collecte.service" in page


def test_a_non_admin_cannot_post_the_apply_route(tmp_path: Path, monkeypatch) -> None:
    write_failed_unit(tmp_path)
    web, calls, fake, module = _apply_client(tmp_path, None)
    monkeypatch.setattr(module, "request_restart_unit", fake)

    reply = as_user(web).post("/boot-check/apply/failed_units", data={"unit": "recours-collecte.service", "host": ""})

    assert reply.status_code == 403
    assert calls == []


def test_applying_to_a_unit_not_currently_listed_as_failed_does_nothing(tmp_path: Path, monkeypatch) -> None:
    """The code decides what may run, never the form: a unit this page is not
    currently showing as failed (stale form, crafted request) is refused here,
    before the host component is even asked."""

    write_failed_unit(tmp_path, "recours-collecte.service")
    web, calls, fake, module = _apply_client(tmp_path, None)
    monkeypatch.setattr(module, "request_restart_unit", fake)
    web = signed_in(web)

    reply = web.post("/boot-check/apply/failed_units", data={"unit": "some-other.service", "host": ""})

    assert reply.status_code == 303
    assert calls == []


def test_applying_to_a_control_that_is_not_failed_units_does_nothing(tmp_path: Path, monkeypatch) -> None:
    write(tmp_path, "warning")  # "containers" is in anomaly, not "failed_units"
    web, calls, fake, module = _apply_client(tmp_path, None)
    monkeypatch.setattr(module, "request_restart_unit", fake)
    web = signed_in(web)

    reply = web.post("/boot-check/apply/containers", data={"unit": "olala", "host": ""})

    assert reply.status_code == 303
    assert calls == []


def test_a_timed_out_result_is_journaled_too_with_a_warning_badge(tmp_path: Path, monkeypatch) -> None:
    from aistack.boot_checks.actions import ActionResult

    write_failed_unit(tmp_path)
    web, calls, fake, module = _apply_client(tmp_path, ActionResult("timeout"))
    monkeypatch.setattr(module, "request_restart_unit", fake)
    web = signed_in(web)

    web.post("/boot-check/apply/failed_units", data={"unit": "recours-collecte.service", "host": ""})
    page = web.get("/boot-check/?lang=en").text

    assert "no answer within 10 seconds" in page
