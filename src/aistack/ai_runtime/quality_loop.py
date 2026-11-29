"""
The quality loop (CADRAGE 2026-11-29, boucle-qualite-reponses-ia): a 4th
AI Runtime operation, `evaluate`, judges whether the three answers already
given for a finding (`reason`/`explain`/`recommend`, via
`aistack.troubleshooting.guide.run_diagnosis`) are pertinent — it never
gives a new answer to the finding itself (decisions 1-2).

Run automatically by the vigil, every pass (decision 3), over every
subject's current reasoning-history round that has not yet been judged.
A verdict that is not `relevant` triggers one more round for the same
finding, with a prompt addition naming what the previous verdict found
wanting — up to `MAX_ATTEMPTS` rounds in all, so a finding the engine
keeps judging poorly stops retrying rather than looping for ever
(decision 5's anti-loop guard).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aistack.ai_runtime import reasoning_history as history
from aistack.ai_runtime.operations import RELEVANT, evaluation_context, split_verdict
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.runtime_finding import MatchedLine, RuntimeFinding
from aistack.contracts.runtime_observation import LogEntry
from aistack.troubleshooting.guide import OPERATIONS, run_diagnosis

# One redéclenchement is given after a judgement that is not `relevant` —
# two rounds in all for a subject — before the loop leaves it flagged and
# stops asking about it (decision 5).
MAX_ATTEMPTS = 2

Ask = Callable[..., AIRuntimeAnswer]


@dataclass(frozen=True)
class QualityLoopResult:
    """What one pass of the loop did, for the caller to log or display."""

    evaluated: int = 0
    relevant: int = 0
    needs_review: int = 0
    off_topic: int = 0
    unreachable: int = 0
    retried: int = 0
    gave_up: int = 0


def _placeholder_evidence() -> tuple[MatchedLine, ...]:
    """
    A finding reconstructed from the reasoning history carries no stored
    evidence (`serialize_ai_reasoning` never kept it) — but a
    `RuntimeFinding` must cite at least one. The original detail is gone
    regardless, so the retry's `context` passed to `run_diagnosis` below
    is `retry_context` alone (what the previous verdict found wanting),
    not `finding.evidence_text()` — unlike a fresh (non-retry) call, which
    now sends `evidence_text()` as `context` so `reason`/`explain`/
    `recommend` can read the specific fact a finding's `interpretation`
    leaves out. A placeholder evidence here would only add noise, never
    a fact worth sending.
    """

    return (MatchedLine(LogEntry(offset=0, text="(evidence not kept in the reasoning history)")),)


def _finding_of(entry: dict[str, Any]) -> RuntimeFinding:
    found = entry["finding"]
    return RuntimeFinding(
        subject=str(found["subject"]),
        signature=str(found["signature"]),
        interpretation=str(found["interpretation"]),
        remediation=str(found["remediation"]),
        confidence=str(found["confidence"]),
        grounding="ai-reasoning history",
        evidence=_placeholder_evidence(),
        qualifications=tuple(found.get("qualifications") or ()),
    )


def _text_of(answers: list[dict[str, Any]], operation: str) -> str:
    found = next((a for a in answers if a.get("operation") == operation), None)
    if found is None or not found.get("reachable"):
        return ""
    return str(found.get("response") or "")


def _record_retry(output_dir: Path, attempt: int) -> Callable[[RuntimeFinding, tuple[AIRuntimeAnswer, ...]], Any]:
    def record(finding: RuntimeFinding, answers: tuple[AIRuntimeAnswer, ...]) -> None:
        history.record_ai_reasoning(finding, answers, output_dir, attempt=attempt)

    return record


def run_quality_loop(
    ask: Ask,
    language: str,
    output_dir: Path | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> QualityLoopResult:
    """
    One vigil pass: judge every subject's current round not yet judged,
    and retry the ones judged `needs_review` or `off_topic` while an
    attempt remains. `ask` is `(finding, operation, language, context=...)
    -> AIRuntimeAnswer` — the same shape `evaluate` and `reason`/
    `explain`/`recommend` all share, so one journaled, policy-routed
    callable serves both the judging and the redéclenchement.
    """

    output_dir = output_dir if output_dir is not None else history.DEFAULT_OUTPUT_DIR
    tally = {"evaluated": 0, "relevant": 0, "needs_review": 0, "off_topic": 0, "unreachable": 0, "retried": 0, "gave_up": 0}

    for entry in history.all_latest(output_dir):
        evaluation = entry.get("evaluation")
        if evaluation is not None and evaluation.get("reachable"):
            continue  # already judged

        answers = entry.get("answers") or []
        if len(answers) < len(OPERATIONS):
            continue  # a round still being asked for is not judged yet

        finding = _finding_of(entry)
        context = evaluation_context(
            _text_of(answers, "reason"), _text_of(answers, "explain"), _text_of(answers, "recommend")
        )
        answer = ask(finding, "evaluate", language, context=context)
        tally["evaluated"] += 1

        if not answer.reachable:
            tally["unreachable"] += 1
            history.attach_evaluation(
                finding.subject,
                {"verdict": "", "detail": "", "model": answer.model, "reachable": False, "unreachable_reason": answer.unreachable_reason},
                output_dir,
            )
            continue  # neither judged nor retried; tried again next pass

        verdict, detail = split_verdict(answer.response)
        history.attach_evaluation(
            finding.subject,
            {"verdict": verdict, "detail": detail, "model": answer.model, "reachable": True, "unreachable_reason": ""},
            output_dir,
        )

        if verdict == RELEVANT:
            tally["relevant"] += 1
            continue

        tally[verdict] = tally.get(verdict, 0) + 1

        attempt = int(entry.get("attempt") or 1)
        if attempt >= max_attempts:
            tally["gave_up"] += 1
            continue

        retry_context = (
            f"A previous answer to this finding was judged {verdict}: "
            f"{detail or 'no detail was given'}. Give a different, more careful answer."
        )
        new_answers: dict[str, AIRuntimeAnswer] = {}
        run_diagnosis(finding, language, new_answers, ask, _record_retry(output_dir, attempt + 1), context=retry_context)
        tally["retried"] += 1

    return QualityLoopResult(**tally)
