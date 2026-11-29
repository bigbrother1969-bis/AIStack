"""
AI Reasoning History — `aistack.ai_runtime.reasoning_history`, J7
(`claude/PLAN-TRAJECTOIRE-2026-09-04.md`), scoped with the owner
2026-09-18 against three decisions:

- **One entry per finding**, combining `reason`/`explain`/
  `recommend` together, not three independently-versioned entries.
- **One stream per finding subject**
  (`reports/generated/ai-reasoning/<subject>.json`), not one shared
  stream for every subject.
- **Traced unconditionally**, including when every `AIRuntimeAnswer`
  is `reachable=False` — no cadence gate like `decision_history`'s
  own "only on change".

`serialize_ai_reasoning`/`record_ai_reasoning` are pure and
file-writing, not host-touching (no Ollama, no Docker) — fully
covered here rather than verified live.
"""

from __future__ import annotations

import json
from pathlib import Path

from aistack.ai_runtime.reasoning_history import (
    DEFAULT_OUTPUT_DIR,
    all_latest,
    attach_evaluation,
    pertinence_counts,
    record_ai_reasoning,
    reasoning_history_path,
    serialize_ai_reasoning,
)
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.resource_reading import ContainerCpuReading
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding
from aistack.kernel.time import Provenance, VersionId


_VERSION = VersionId(subject="booklore_db", sequence=1)
_PROVENANCE = Provenance(origin="aistack.cli.ai_reason")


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
                reading=ContainerCpuReading(
                    container="booklore_db", cpu_percent=12.2
                ),
            ),
        ),
        qualifications=("OPS-0004/sustainability-anomaly",),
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


def _answers(reachable: bool = True) -> tuple[AIRuntimeAnswer, ...]:
    return (
        _answer("reason", reachable=reachable),
        _answer("explain", reachable=reachable),
        _answer("recommend", reachable=reachable),
    )


# --------------------------------------------------------------------
# serialize_ai_reasoning
# --------------------------------------------------------------------


def test_serialize_carries_the_finding_and_every_answer():
    serialized = serialize_ai_reasoning(
        _finding(), _answers(), version=_VERSION, provenance=_PROVENANCE
    )

    assert serialized["finding"]["subject"] == "booklore_db"
    assert serialized["finding"]["signature"] == "OPS-0001/S-003"
    assert serialized["finding"]["qualifications"] == [
        "OPS-0004/sustainability-anomaly"
    ]
    assert [a["operation"] for a in serialized["answers"]] == [
        "reason",
        "explain",
        "recommend",
    ]
    assert all(a["response"] == "a response" for a in serialized["answers"])


def test_serialize_carries_version_and_provenance():
    serialized = serialize_ai_reasoning(
        _finding(), _answers(), version=_VERSION, provenance=_PROVENANCE
    )

    assert serialized["version"] == {"subject": "booklore_db", "sequence": 1}
    assert serialized["provenance"] == {
        "origin": "aistack.cli.ai_reason",
        "causality": None,
    }


def test_serialize_carries_unreachable_answers_unchanged():
    serialized = serialize_ai_reasoning(
        _finding(),
        _answers(reachable=False),
        version=_VERSION,
        provenance=_PROVENANCE,
    )

    assert all(a["reachable"] is False for a in serialized["answers"])
    assert all(a["unreachable_reason"] == "engine unreachable" for a in serialized["answers"])


def test_the_result_is_actually_json_serializable():
    serialized = serialize_ai_reasoning(
        _finding(), _answers(), version=_VERSION, provenance=_PROVENANCE
    )

    json.dumps(serialized)


# --------------------------------------------------------------------
# reasoning_history_path
# --------------------------------------------------------------------


def test_reasoning_history_path_is_scoped_by_subject(tmp_path: Path):
    path = reasoning_history_path("booklore_db", tmp_path)

    assert path == tmp_path / "booklore_db.json"


# --------------------------------------------------------------------
# record_ai_reasoning
# --------------------------------------------------------------------


def test_record_ai_reasoning_writes_to_the_subject_s_own_file(tmp_path: Path):
    written = record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    assert written == tmp_path / "booklore_db.json"
    content = json.loads(written.read_text(encoding="utf-8"))
    assert content["finding"]["subject"] == "booklore_db"


def test_record_ai_reasoning_keeps_two_subjects_independent(tmp_path: Path):
    record_ai_reasoning(_finding(subject="booklore_db"), _answers(), output_dir=tmp_path)
    record_ai_reasoning(
        _finding(subject="frigate"),
        _answers(),
        output_dir=tmp_path,
    )

    booklore = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    frigate = json.loads((tmp_path / "frigate.json").read_text(encoding="utf-8"))
    assert booklore["version"] == {"subject": "booklore_db", "sequence": 1}
    assert frigate["version"] == {"subject": "frigate", "sequence": 1}


def test_record_ai_reasoning_advances_the_version_sequence_per_subject(
    tmp_path: Path,
):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    content = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["version"] == {"subject": "booklore_db", "sequence": 2}


def test_record_ai_reasoning_writes_even_when_every_answer_is_unreachable(
    tmp_path: Path,
):
    written = record_ai_reasoning(
        _finding(), _answers(reachable=False), output_dir=tmp_path
    )

    assert written.exists()
    content = json.loads(written.read_text(encoding="utf-8"))
    assert all(a["reachable"] is False for a in content["answers"])


def test_record_ai_reasoning_keeps_history_like_every_other_historicised_artifact(
    tmp_path: Path,
):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    history_dir = tmp_path / "history" / "booklore_db"
    assert len(list(history_dir.glob("*.json"))) == 2


def test_default_output_dir_is_under_reports_generated():
    assert DEFAULT_OUTPUT_DIR == Path("reports/generated/ai-reasoning")


def test_a_path_subject_is_written_inside_the_output_dir(tmp_path: Path):
    """Found 2026-10-03: `/media/BACKUP/nextcloud` was written to the backup disk."""

    output_dir = tmp_path / "ai-reasoning"

    written = record_ai_reasoning(
        _finding(subject="/media/BACKUP/nextcloud"), _answers(), output_dir=output_dir
    )

    assert written.parent == output_dir
    assert written == reasoning_history_path("/media/BACKUP/nextcloud", output_dir)
    assert json.loads(written.read_text(encoding="utf-8"))["finding"]["subject"] == (
        "/media/BACKUP/nextcloud"
    )
    assert [path for path in tmp_path.rglob("*") if output_dir not in path.parents and path != output_dir] == []


# --------------------------------------------------------------------
# attempt / evaluation — the quality loop's own fields
# (CADRAGE 2026-11-29, boucle-qualite-reponses-ia)
# --------------------------------------------------------------------


def test_a_fresh_round_defaults_to_attempt_one_and_no_evaluation():
    serialized = serialize_ai_reasoning(_finding(), _answers(), version=_VERSION, provenance=_PROVENANCE)

    assert serialized["attempt"] == 1
    assert serialized["evaluation"] is None


def test_record_ai_reasoning_carries_the_attempt_and_evaluation_through(tmp_path: Path):
    written = record_ai_reasoning(
        _finding(), _answers(), output_dir=tmp_path, attempt=2, evaluation={"verdict": "relevant"}
    )

    content = json.loads(written.read_text(encoding="utf-8"))
    assert content["attempt"] == 2
    assert content["evaluation"] == {"verdict": "relevant"}


# --------------------------------------------------------------------
# all_latest
# --------------------------------------------------------------------


def test_all_latest_is_empty_for_a_directory_that_does_not_exist(tmp_path: Path):
    assert all_latest(tmp_path / "absent") == []


def test_all_latest_reads_every_subject_s_current_round(tmp_path: Path):
    record_ai_reasoning(_finding(subject="booklore_db"), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(subject="frigate"), _answers(), output_dir=tmp_path)

    subjects = {entry["finding"]["subject"] for entry in all_latest(tmp_path)}
    assert subjects == {"booklore_db", "frigate"}


def test_all_latest_never_descends_into_the_history_subdirectory(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)  # a second round, kept in history/

    assert len(all_latest(tmp_path)) == 1


def test_all_latest_skips_a_file_that_cannot_be_parsed(tmp_path: Path):
    record_ai_reasoning(_finding(subject="booklore_db"), _answers(), output_dir=tmp_path)
    (tmp_path / "damaged.json").write_text("{not json", encoding="utf-8")

    subjects = {entry["finding"]["subject"] for entry in all_latest(tmp_path)}
    assert subjects == {"booklore_db"}


# --------------------------------------------------------------------
# attach_evaluation
# --------------------------------------------------------------------


def test_attach_evaluation_annotates_the_existing_round_in_place(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    attach_evaluation("booklore_db", {"verdict": "relevant", "detail": "fine", "reachable": True}, tmp_path)

    content = json.loads((tmp_path / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["evaluation"] == {"verdict": "relevant", "detail": "fine", "reachable": True}
    assert content["version"] == {"subject": "booklore_db", "sequence": 1}  # no new round written


def test_attach_evaluation_writes_no_new_history_version(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    attach_evaluation("booklore_db", {"verdict": "relevant"}, tmp_path)

    assert len(list((tmp_path / "history" / "booklore_db").glob("*.json"))) == 1


def test_attach_evaluation_on_a_subject_with_no_round_does_nothing(tmp_path: Path):
    assert attach_evaluation("nobody_here", {"verdict": "relevant"}, tmp_path) is None
    assert not (tmp_path / "nobody_here.json").exists()


# --------------------------------------------------------------------
# pertinence_counts
# --------------------------------------------------------------------


def test_pertinence_counts_is_all_zero_with_nothing_judged(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)

    assert pertinence_counts(tmp_path) == {"relevant": 0, "needs_review": 0, "off_topic": 0}


def test_pertinence_counts_tallies_judged_subjects_by_verdict(tmp_path: Path):
    record_ai_reasoning(_finding(subject="booklore_db"), _answers(), output_dir=tmp_path)
    record_ai_reasoning(_finding(subject="frigate"), _answers(), output_dir=tmp_path)
    attach_evaluation("booklore_db", {"verdict": "relevant", "reachable": True}, tmp_path)
    attach_evaluation("frigate", {"verdict": "off_topic", "reachable": True}, tmp_path)

    assert pertinence_counts(tmp_path) == {"relevant": 1, "needs_review": 0, "off_topic": 1}


def test_pertinence_counts_excludes_an_unreachable_evaluation_result(tmp_path: Path):
    record_ai_reasoning(_finding(), _answers(), output_dir=tmp_path)
    attach_evaluation("booklore_db", {"verdict": "relevant", "reachable": False}, tmp_path)

    assert pertinence_counts(tmp_path) == {"relevant": 0, "needs_review": 0, "off_topic": 0}
