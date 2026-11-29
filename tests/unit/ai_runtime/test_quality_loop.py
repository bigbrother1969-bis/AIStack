"""
The quality loop (CADRAGE 2026-11-29, boucle-qualite-reponses-ia): one
vigil pass judges every subject's pending reasoning-history round and
retries the ones found wanting, up to the attempt cap (decision 5).
"""

from __future__ import annotations

import json
from pathlib import Path

from aistack.ai_runtime.quality_loop import QualityLoopResult, run_quality_loop
from aistack.ai_runtime.reasoning_history import record_ai_reasoning
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.resource_reading import ContainerCpuReading
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding


def _finding(**overrides) -> RuntimeFinding:
    defaults = dict(
        subject="booklore_db",
        signature="OPS-0001/S-003",
        interpretation="unexplained CPU consumption correlates with a hot sensor",
        remediation="declare booklore_db in resource_priority.yml",
        confidence="high",
        grounding="OPS-0003/booklore_db",
        evidence=(
            CitedReading(
                provider="aistack.provider.docker",
                reading=ContainerCpuReading(container="booklore_db", cpu_percent=12.2),
            ),
        ),
        qualifications=(),
    )
    defaults.update(overrides)
    return RuntimeFinding(**defaults)


def _answer(operation: str, *, reachable: bool = True, **overrides) -> AIRuntimeAnswer:
    defaults = dict(
        operation=operation,
        subject="booklore_db",
        model="qwen2.5:0.5b",
        prompt=f"prompt for {operation}",
        response="a response" if reachable else "",
        reachable=reachable,
        unreachable_reason="" if reachable else "engine unreachable",
    )
    defaults.update(overrides)
    return AIRuntimeAnswer(**defaults)


def _answers() -> tuple[AIRuntimeAnswer, ...]:
    return (_answer("reason"), _answer("explain"), _answer("recommend"))


class FakeAsk:
    """Hands back scripted answers, one per call, keyed by operation; records every call made."""

    def __init__(self, evaluate_responses: list[str] | None = None):
        self._evaluate_responses = list(evaluate_responses or [])
        self.calls: list[tuple[str, str]] = []  # (subject, operation)

    def __call__(self, finding, operation, language, context: str = "") -> AIRuntimeAnswer:
        self.calls.append((finding.subject, operation))
        if operation == "evaluate":
            response = self._evaluate_responses.pop(0) if self._evaluate_responses else "VERDICT: relevant\nFine."
            return AIRuntimeAnswer(
                operation="evaluate", subject=finding.subject, model="m", prompt="p",
                response=response, reachable=bool(response),
                unreachable_reason="" if response else "no model is configured",
            )
        return AIRuntimeAnswer(
            operation=operation, subject=finding.subject, model="m", prompt="p",
            response=f"a new {operation}", reachable=True,
        )


# --------------------------------------------------------------------
# Nothing to judge
# --------------------------------------------------------------------


def test_an_empty_directory_judges_nothing(tmp_path: Path):
    result = run_quality_loop(FakeAsk(), "fr", tmp_path)

    assert result == QualityLoopResult()


def test_an_incomplete_round_is_left_for_a_later_pass(tmp_path: Path):
    record_ai_reasoning(_finding(), (_answer("reason"),), output_dir=tmp_path)  # only one of three

    ask = FakeAsk()
    result = run_quality_loop(ask, "fr", tmp_path)

    assert result.evaluated == 0
    assert ask.calls == []


# --------------------------------------------------------------------
# A verdict of relevant: judged once, never retried
# --------------------------------------------------------------------


def test_a_relevant_verdict_is_recorded_and_not_retried(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    result = run_quality_loop(FakeAsk(["VERDICT: relevant\nAll good."]), "fr", tmp_path)

    assert result == QualityLoopResult(evaluated=1, relevant=1)
    content = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["evaluation"]["verdict"] == "relevant"
    assert content["evaluation"]["detail"] == "All good."


def test_a_round_already_judged_relevant_is_not_judged_again(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    run_quality_loop(FakeAsk(["VERDICT: relevant\nFine."]), "fr", tmp_path)

    ask = FakeAsk()
    result = run_quality_loop(ask, "fr", tmp_path)

    assert result == QualityLoopResult()
    assert ask.calls == []


# --------------------------------------------------------------------
# A verdict that is not relevant: one redéclenchement, then a new round
# left for the loop's next pass
# --------------------------------------------------------------------


def test_a_needs_review_verdict_triggers_one_retry_round(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    ask = FakeAsk(["VERDICT: needs_review\nUnclear."])
    result = run_quality_loop(ask, "fr", tmp_path)

    assert result == QualityLoopResult(evaluated=1, needs_review=1, retried=1)
    assert ("booklore_db", "evaluate") in ask.calls
    assert ("booklore_db", "reason") in ask.calls
    assert ("booklore_db", "explain") in ask.calls
    assert ("booklore_db", "recommend") in ask.calls

    content = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["attempt"] == 2
    assert content["evaluation"] is None  # the new round is not judged yet
    assert all(a["response"] == f"a new {a['operation']}" for a in content["answers"])


def test_the_retry_context_names_the_earlier_verdict(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    class RecordingAsk(FakeAsk):
        def __init__(self):
            super().__init__(["VERDICT: off_topic\nWrong subject."])
            self.contexts: list[str] = []

        def __call__(self, finding, operation, language, context: str = ""):
            self.contexts.append(context)
            return super().__call__(finding, operation, language, context=context)

    ask = RecordingAsk()
    run_quality_loop(ask, "fr", tmp_path)

    reason_context = ask.contexts[ask.calls.index(("booklore_db", "reason"))]
    assert "off_topic" in reason_context
    assert "Wrong subject." in reason_context


def test_a_second_consecutive_bad_verdict_gives_up_rather_than_retrying_again(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path, attempt=2)

    ask = FakeAsk(["VERDICT: needs_review\nStill unclear."])
    result = run_quality_loop(ask, "fr", tmp_path, max_attempts=2)

    assert result == QualityLoopResult(evaluated=1, needs_review=1, gave_up=1)
    assert ("booklore_db", "reason") not in ask.calls


# --------------------------------------------------------------------
# An unreachable `evaluate` call: tried again next pass, never counted
# as a verdict and never retried
# --------------------------------------------------------------------


def test_an_unreachable_evaluate_call_is_neither_judged_nor_retried(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    result = run_quality_loop(FakeAsk([""]), "fr", tmp_path)

    assert result == QualityLoopResult(evaluated=1, unreachable=1)
    content = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["evaluation"]["reachable"] is False


def test_an_unreachable_evaluate_call_is_retried_on_the_next_pass(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    run_quality_loop(FakeAsk([""]), "fr", tmp_path)

    ask = FakeAsk(["VERDICT: relevant\nFine now."])
    result = run_quality_loop(ask, "fr", tmp_path)

    assert result == QualityLoopResult(evaluated=1, relevant=1)


# --------------------------------------------------------------------
# Several subjects in one pass
# --------------------------------------------------------------------


def test_every_subject_with_a_pending_round_is_judged_in_one_pass(tmp_path: Path):
    record_ai_reasoning(_finding(subject="booklore_db"), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(subject="frigate"), _answers(), output_dir=tmp_path)

    result = run_quality_loop(FakeAsk(["VERDICT: relevant\nOk.", "VERDICT: relevant\nOk."]), "fr", tmp_path)

    assert result == QualityLoopResult(evaluated=2, relevant=2)
