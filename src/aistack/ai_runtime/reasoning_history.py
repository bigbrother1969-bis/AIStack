from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aistack.history.subject_names import stem_for_subject
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.runtime_finding import RuntimeFinding
from aistack.generators.history import write_artifact_with_history, write_view
from aistack.kernel.time import Provenance, VersionId, next_version_from_history


# AI reasoning history: one stream per finding subject, one entry per finding
# combining all its operations (reason/explain/recommend). Recorded even when
# the engine was unreachable, since that is itself an outcome.
DEFAULT_OUTPUT_DIR = Path("reports/generated/ai-reasoning")


def reasoning_history_path(
    subject: str, output_dir: Path = DEFAULT_OUTPUT_DIR
) -> Path:
    """The stable "latest" path of one subject's reasoning history."""

    return output_dir / f"{stem_for_subject(subject)}.json"


def serialize_ai_reasoning(
    finding: RuntimeFinding,
    answers: tuple[AIRuntimeAnswer, ...],
    *,
    version: VersionId,
    provenance: Provenance,
    attempt: int = 1,
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    The JSON-safe shape of one reasoning history entry: the finding and every
    operation's full answer (prompt, response, model, reachability), so the
    reasoning can be read back without re-running the call.

    `attempt` (CADRAGE 2026-11-29, boucle-qualite-reponses-ia) counts this
    round among the redéclenchements the quality loop allows for one
    subject — 1 for a first round, 2 for the one round it retries after a
    verdict that is not `relevant`. `evaluation` is that verdict and its
    detail once the loop has judged this round — `None` until then.
    """

    return {
        "version": {
            "subject": version.subject,
            "sequence": version.sequence,
        },
        "provenance": {
            "origin": provenance.origin,
            "causality": provenance.causality,
        },
        "finding": {
            "subject": finding.subject,
            "signature": finding.signature,
            "interpretation": finding.interpretation,
            "remediation": finding.remediation,
            "confidence": finding.confidence,
            "qualifications": list(finding.qualifications),
        },
        "answers": [
            {
                "operation": answer.operation,
                "model": answer.model,
                "prompt": answer.prompt,
                "response": answer.response,
                "reachable": answer.reachable,
                "unreachable_reason": answer.unreachable_reason,
                "language": answer.language,
            }
            for answer in answers
        ],
        "attempt": attempt,
        "evaluation": evaluation,
    }


def record_ai_reasoning(
    finding: RuntimeFinding,
    answers: tuple[AIRuntimeAnswer, ...],
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    attempt: int = 1,
    evaluation: dict[str, Any] | None = None,
) -> Path:
    """
    Persist one finding's reasoning round to its subject's history stream
    and return the "latest" path written.

    `version` counts the subject's existing history on disk, so it survives
    process restarts. `provenance.causality` stays `None`: no request
    triggers a reasoning run.
    """

    path = reasoning_history_path(finding.subject, output_dir)
    version = next_version_from_history(path.parent, path.stem)
    provenance = Provenance(origin="aistack.cli.ai_reason")

    content = (
        json.dumps(
            serialize_ai_reasoning(
                finding,
                answers,
                version=version,
                provenance=provenance,
                attempt=attempt,
                evaluation=evaluation,
            ),
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )

    latest_path, _ = write_artifact_with_history(content, path)

    return latest_path


def all_latest(output_dir: Path = DEFAULT_OUTPUT_DIR) -> list[dict[str, Any]]:
    """
    Every subject's current round, read straight off disk — `output_dir`'s
    own `*.json` files are each a subject's "latest" (the history of older
    rounds lives one level down, under `history/`, so this never descends
    into it). A file that cannot be parsed is skipped rather than raised:
    one damaged subject must not stop the quality loop from judging every
    other one.
    """

    if not output_dir.is_dir():
        return []

    found = []
    for path in sorted(output_dir.glob("*.json")):
        try:
            found.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return found


def attach_evaluation(
    subject: str, evaluation: dict[str, Any], output_dir: Path = DEFAULT_OUTPUT_DIR
) -> Path | None:
    """
    Annotate `subject`'s current round with its `evaluate` verdict, in
    place — this judges the round that is already there, it is not a new
    one, so unlike `record_ai_reasoning` it writes no new history version.
    `None` when the subject has no current round to annotate (it was
    deleted, or the loop raced a first write — either way, nothing to
    attach to, and no file is created).
    """

    path = reasoning_history_path(subject, output_dir)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    data["evaluation"] = evaluation
    return write_view(json.dumps(data, indent=2, ensure_ascii=False) + "\n", path)


def pertinence_counts(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, int]:
    """
    How many subjects' current round were judged `relevant`, `needs_review`
    or `off_topic` (CADRAGE 2026-11-29, decision 4) — a round not yet
    judged, or whose `evaluate` call itself could not be answered, counts
    towards neither: "not measured" must never read as "fine".
    """

    from aistack.ai_runtime.operations import VERDICTS  # local: avoids a cycle at import time

    counts = {verdict: 0 for verdict in VERDICTS}
    for entry in all_latest(output_dir):
        evaluation = entry.get("evaluation")
        if not evaluation or not evaluation.get("reachable"):
            continue
        verdict = str(evaluation.get("verdict") or "")
        if verdict in counts:
            counts[verdict] += 1
    return counts
