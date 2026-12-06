"""`/self-monitoring/` and `/self-monitoring/state` (CADRAGE 2026-11-29,
auto-detection-pannes-pipeline-rendu, point 7), and the cartouche's indicator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.vigil.self_monitoring import record
from aistack.web.app import WebPaths, create_app
from tests.unit.web.test_api_keys_settings import LANGUAGES, LISTENERS
from tests.unit.web_signed_in import as_advanced, as_user, signed_in

NOW = "2026-11-29T12:00:00+00:00"


def client(tmp_path: Path, port: int = 8186) -> TestClient:
    app = create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths())
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


class _Engine:
    """Same shape as `boot_check`'s own test double: records what it is asked, never leaves the test."""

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
        ask_self_monitoring=engine.ask,
        run_in_background=lambda job: job(),
    )
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False), engine


def test_the_state_is_empty_without_a_session(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "boom", NOW, tmp_path / "self-monitoring.json")

    assert client(tmp_path).get("/self-monitoring/state").json() == {}


def test_the_state_says_ok_when_nothing_has_failed(tmp_path: Path) -> None:
    record("aistack.cli.console_render", True, "", NOW, tmp_path / "self-monitoring.json")
    record("aistack.cli.health_render", True, "", NOW, tmp_path / "self-monitoring.json")

    found = signed_in(client(tmp_path)).get("/self-monitoring/state?lang=en").json()

    assert found["ok"] is True
    assert "nothing to report" in found["text"]


def test_the_state_says_failing_when_one_render_has(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "ValueError: boom", NOW, tmp_path / "self-monitoring.json")

    found = signed_in(client(tmp_path)).get("/self-monitoring/state?lang=fr").json()

    assert found["ok"] is False
    assert "échec" in found["text"]


def test_the_page_lists_both_modules_and_the_failing_one_s_detail(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "ValueError: boom", NOW, tmp_path / "self-monitoring.json")
    record("aistack.cli.health_render", True, "", NOW, tmp_path / "self-monitoring.json")

    page = signed_in(client(tmp_path)).get("/self-monitoring/?lang=en").text

    assert "Console" in page and "Health Cockpit" in page
    assert "ValueError: boom" in page


def test_a_module_never_checked_shows_as_ok(tmp_path: Path) -> None:
    page = signed_in(client(tmp_path)).get("/self-monitoring/?lang=en").text

    assert "Console" in page and "Health Cockpit" in page
    assert "action=\"/self-monitoring/ask/" not in page


def test_an_admin_sees_the_ai_button_on_the_failing_module_only(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "boom", NOW, tmp_path / "self-monitoring.json")
    record("aistack.cli.health_render", True, "", NOW, tmp_path / "self-monitoring.json")
    web, _ = ai_client(tmp_path)

    page = signed_in(web).get("/self-monitoring/?lang=en").text

    assert "action=\"/self-monitoring/ask/aistack.cli.console_render\"" in page
    assert "action=\"/self-monitoring/ask/aistack.cli.health_render\"" not in page


def test_a_non_admin_never_sees_the_ai_button(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "boom", NOW, tmp_path / "self-monitoring.json")
    web, _ = ai_client(tmp_path)

    page = as_advanced(web).get("/self-monitoring/?lang=en").text

    assert "/ask/aistack.cli.console_render" not in page


def test_a_non_admin_cannot_post_the_ask_route(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "boom", NOW, tmp_path / "self-monitoring.json")
    web, engine = ai_client(tmp_path)

    assert as_user(web).post("/self-monitoring/ask/aistack.cli.console_render").status_code == 403
    assert engine.asked == []


def test_asking_about_a_module_not_failing_does_nothing(tmp_path: Path) -> None:
    record("aistack.cli.console_render", True, "", NOW, tmp_path / "self-monitoring.json")
    web, engine = ai_client(tmp_path)
    web = signed_in(web)

    assert web.post("/self-monitoring/ask/aistack.cli.console_render").status_code == 303
    assert engine.asked == []


def test_an_admin_asking_shows_its_three_opinions_and_is_asked_once(tmp_path: Path) -> None:
    record("aistack.cli.console_render", False, "boom", NOW, tmp_path / "self-monitoring.json")
    web, engine = ai_client(tmp_path)
    web = signed_in(web)

    reply = web.post("/self-monitoring/ask/aistack.cli.console_render")
    assert reply.status_code == 303

    body = web.get("/self-monitoring/?lang=en").text
    assert [operation for operation, _ in engine.asked] == ["reason", "explain", "recommend"]
    assert all(subject.startswith("self_monitoring:") for _, subject in engine.asked)
    assert "reason answer" in body and "explain answer" in body and "recommend answer" in body
    assert web.post("/self-monitoring/ask/aistack.cli.console_render").status_code == 303
    assert len(engine.asked) == 3

    # The engine must receive the actual fact the vigil captured ("boom"), not just the
    # generic interpretation/remediation — otherwise it cannot name a specific fix.
    assert all(context == "boom" for context in engine.contexts)


def test_the_cartouche_has_the_static_label_that_links_to_the_page() -> None:
    from aistack.health.cockpit import HealthCockpit, HealthDomain
    from aistack.renderers.console.html import render_html
    from tests.unit.renderers.console.test_console_html import selection_ui_link

    document = render_html((selection_ui_link(),), cockpit=HealthCockpit(domains=(HealthDomain(name="Stockage", instrumented=True),)))

    assert 'id="self-monitoring-indicator"' in document and 'href="/self-monitoring/"' in document
    assert "Auto-surveillance" in document and "<script" not in document
