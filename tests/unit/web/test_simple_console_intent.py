"""
La question « est-ce probablement voulu ? » (ADR-0037, M3) : ce que l'IA répond est un avis à côté du
constat, jamais une décision. Les tests de l'opération, puis ceux de la console simplifiée.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aistack.ai_runtime.operations import INTENTS, intent, split_intent
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.runtime_finding import RuntimeFinding
from aistack.decisions import store
from aistack.i18n import Language, Languages
from aistack.web.app import create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))
PORT = "security:exposure.port"


class Scripted:
    """A model that says what it was told to say, and remembers what it was asked."""

    def __init__(self, text: str, reason: str = "") -> None:
        self.text = text
        self.reason = reason
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> tuple[str, str]:
        self.prompts.append(prompt)
        return self.text, self.reason


class Matter:
    subject = "port 8187"
    signature = "SEC/exposure"
    interpretation = "port 8187 listens on all interfaces"
    remediation = "restrict it"
    confidence = "high"
    qualifications: tuple[str, ...] = ()


def test_the_three_words_are_the_whole_vocabulary():
    assert INTENTS == ("likely", "unlikely", "unknown")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("INTENT: likely\nLe port sert le relais TV.", ("likely", "Le port sert le relais TV.")),
        ("intent: UNLIKELY\nRien n'indique un choix.", ("unlikely", "Rien n'indique un choix.")),
        ("Je dirais que oui.\nINTENT: unknown\nPeu de faits.", ("unknown", "Je dirais que oui.\n\nPeu de faits.")),
        ("Oui, c'est voulu, sans doute.", ("unknown", "Oui, c'est voulu, sans doute.")),
        ("INTENT: certainly\nOui.", ("unknown", "INTENT: certainly\nOui.")),
        ("", ("unknown", "")),
    ],
)
def test_an_answer_that_does_not_follow_the_format_is_never_read_as_likely(text: str, expected: tuple[str, str]):
    assert split_intent(text) == expected


def test_the_question_states_that_the_owner_decides():
    model = Scripted("INTENT: unknown\nPas de fait.")

    answer = intent(Matter(), model, "m", target_language="fr", context="ouvert depuis le 5 décembre")

    assert answer.operation == "intent"
    assert answer.reachable
    assert answer.response.startswith("INTENT: unknown")
    prompt = model.prompts[0]
    assert "port 8187 listens on all interfaces" in prompt
    assert "ouvert depuis le 5 décembre" in prompt
    assert "the owner alone decides" in prompt
    assert "Écris ces phrases en français" in prompt


def test_without_a_model_nothing_is_sent():
    model = Scripted("INTENT: likely\nx")

    answer = intent(Matter(), model, None)

    assert not answer.reachable
    assert model.prompts == []


def test_a_silent_engine_is_an_unreachable_answer_not_an_opinion():
    answer = intent(Matter(), Scripted("", "timed out"), "m")

    assert not answer.reachable
    assert answer.unreachable_reason == "timed out"


def test_the_detail_is_translated_but_not_the_word():
    translator = Scripted("Le port sert au relais.")

    answer = intent(Matter(), Scripted("INTENT: likely\nThe port serves the relay."), "m", translator=translator)

    assert answer.response == "INTENT: likely\nLe port sert au relais."
    assert "The port serves the relay." in translator.prompts[0]


# --- la console simplifiée



class Engine:
    """The AI of the simplified console: one scripted answer, and a note of what was asked."""

    def __init__(self, text: str = "INTENT: likely\nC'est le relais TV déclaré hier.") -> None:
        self.text = text
        self.asked: list[tuple[str, str]] = []

    def ask(self, finding: RuntimeFinding, operation: str, language: str, context: str = "") -> AIRuntimeAnswer:
        self.asked.append((operation, finding.subject))
        if not self.text:
            return AIRuntimeAnswer(operation, finding.subject, "", "", "", False, "no model is configured")
        return AIRuntimeAnswer(operation, finding.subject, "test-model", "p", self.text, True)


def client(generated: Path, engine: Engine) -> TestClient:
    return TestClient(
        create_app(
            generated, LISTENERS, LANGUAGES, ask_simple_console=engine.ask, run_in_background=lambda job: job()
        ),
        base_url="http://testserver:8186",
        follow_redirects=False,
    )


def security(generated: Path, severity: str = "fix", key: str = "exposure.port") -> None:
    (generated / "security-assessment.json").write_text(
        json.dumps({"security": {"findings": [{"key": key, "severity": severity, "title": "port ouvert"}]}}),
        encoding="utf-8",
    )


def page(web: TestClient) -> str:
    """The simplified console as read: the apostrophes the template escapes, put back."""

    return html.unescape(web.get("/simple").text)


def ask_intent(web: TestClient, ref: str = PORT, domain: str = "security") -> int:
    return web.post(f"/simple/intent/{domain}", data={"ref": ref}).status_code


def test_an_administrator_is_offered_the_question(generated: Path):
    security(generated)

    body = signed_in(client(generated, Engine())).get("/simple").text

    assert "L'IA pense-t-elle que c'est voulu ?" in body
    assert 'action="/simple/intent/security"' in body


def test_a_user_is_not_offered_the_question(generated: Path):
    security(generated)

    assert "L'IA pense-t-elle que c'est voulu" not in as_user(client(generated, Engine())).get("/simple").text


def test_a_user_cannot_ask_it_either(generated: Path):
    security(generated)
    engine = Engine()

    assert ask_intent(as_user(client(generated, engine))) == 403
    assert engine.asked == []


def test_a_finding_too_grave_to_be_wanted_is_not_asked_about(generated: Path):
    security(generated, "urgent")
    engine = Engine()
    web = signed_in(client(generated, engine))

    assert "L'IA pense-t-elle que c'est voulu" not in page(web)
    assert ask_intent(web) == 303
    assert engine.asked == []


def test_the_opinion_is_shown_beside_the_finding(generated: Path):
    security(generated)
    engine = Engine()
    web = signed_in(client(generated, engine))

    assert ask_intent(web) == 303
    body = page(web)

    assert [operation for operation, _ in engine.asked] == ["intent"]
    assert "L'IA pense que c'est probablement voulu." in body
    assert "C'est le relais TV déclaré hier." in body
    assert "c'est toi qui décides" in body
    assert "L'IA pense-t-elle que c'est voulu ?" not in body


def test_an_unlikely_opinion_says_so(generated: Path):
    security(generated)
    web = signed_in(client(generated, Engine("INTENT: unlikely\nRien ne l'explique.")))

    ask_intent(web)

    assert "L'IA ne pense pas que ce soit voulu." in page(web)


def test_an_answer_without_the_format_says_the_ai_cannot_tell(generated: Path):
    security(generated)
    web = signed_in(client(generated, Engine("Oui oui, tout va bien.")))

    ask_intent(web)
    body = page(web)

    assert "L'IA ne peut pas dire si c'est voulu." in body
    assert "probablement voulu" not in body


def test_a_silent_ai_is_said_to_be_silent(generated: Path):
    security(generated)
    web = signed_in(client(generated, Engine("")))

    ask_intent(web)
    body = page(web)

    assert "probablement voulu" not in body
    assert "ai-unreachable" in body


def test_the_opinion_decides_nothing(generated: Path):
    """Even a confident « likely » records nothing: the finding is still counted, the decisions are empty."""

    security(generated)
    web = signed_in(client(generated, Engine()))

    ask_intent(web)
    body = page(web)

    assert store.read(generated) == {}
    assert "port ouvert" in body
    assert 'value="accept"' in body
    assert "Voir ce qui est mis de côté" not in body


def test_the_same_finding_is_asked_once(generated: Path):
    security(generated)
    engine = Engine()
    web = signed_in(client(generated, engine))

    ask_intent(web)
    ask_intent(web)

    assert len(engine.asked) == 1


def test_a_reference_the_gauge_does_not_show_is_not_asked(generated: Path):
    security(generated)
    engine = Engine()
    web = signed_in(client(generated, engine))

    assert ask_intent(web, "security:something.else") == 303
    assert ask_intent(web, domain="elsewhere") == 303
    assert engine.asked == []


def test_an_opinion_about_one_finding_is_not_shown_for_another(generated: Path):
    security(generated)
    web = signed_in(client(generated, Engine()))
    ask_intent(web)

    security(generated, key="exposure.other")
    body = page(web)

    assert "L'IA pense que c'est probablement voulu." not in body
    assert "L'IA pense-t-elle que c'est voulu ?" in body
