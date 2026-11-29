"""
`python -m aistack.cli.ai_quality_loop` — one vigil-driven pass of the
quality loop (CADRAGE 2026-11-29). The loop's own logic is covered in
full by `tests/unit/ai_runtime/test_quality_loop.py`; this is the thin
wiring the Runtime actually executes (`ai_quality.loop`, ADR-0027 § 10).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aistack.cli import ai_quality_loop as cli
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer
from aistack.contracts.resource_reading import ContainerCpuReading
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding
from aistack.ai_runtime.reasoning_history import record_ai_reasoning
from aistack.tasks import ai_quality_loop as task_module


def _finding() -> RuntimeFinding:
    return RuntimeFinding(
        subject="booklore_db",
        signature="OPS-0001/S-003",
        interpretation="unexplained CPU consumption",
        remediation="declare booklore_db in resource_priority.yml",
        confidence="high",
        grounding="OPS-0003/booklore_db",
        evidence=(CitedReading(provider="aistack.provider.docker", reading=ContainerCpuReading(container="booklore_db", cpu_percent=12.2)),),
    )


def _answers() -> tuple[AIRuntimeAnswer, ...]:
    return tuple(
        AIRuntimeAnswer(operation=operation, subject="booklore_db", model="m", prompt="p", response="r", reachable=True)
        for operation in ("reason", "explain", "recommend")
    )


@pytest.fixture
def workspace(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_nothing_to_judge_says_so(workspace: Path, capsys):
    exit_code = cli.main(generated_dir=workspace / "reports" / "generated")

    assert exit_code == 0
    assert "nothing new to judge" in capsys.readouterr().out


def test_a_pending_round_is_judged_through_ask_managed_and_journaled(workspace: Path, monkeypatch, capsys):
    generated_dir = workspace / "reports" / "generated"
    record_ai_reasoning(_finding(), _answers(), output_dir=generated_dir / "ai-reasoning")

    def fake_ask_managed(caller, finding, operation, target_language, context: str = "", **kwargs):
        assert caller == "ai_quality.loop"
        return AIRuntimeAnswer(
            operation=operation, subject=finding.subject, model="m", prompt="p",
            response="VERDICT: relevant\nAll good." if operation == "evaluate" else "r", reachable=True,
        )

    monkeypatch.setattr(task_module, "ask_managed", fake_ask_managed)

    exit_code = cli.main(generated_dir=generated_dir)

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "1 judged" in out
    assert "1 relevant" in out

    content = json.loads((generated_dir / "ai-reasoning" / "booklore_db.json").read_text(encoding="utf-8"))
    assert content["evaluation"]["verdict"] == "relevant"

    journal = (generated_dir / "ai-calls" / "ai-calls.jsonl").read_text(encoding="utf-8")
    assert '"caller": "ai_quality.loop"' in journal


def test_the_runtime_executes_the_task_and_traces_it(workspace: Path):
    generated_dir = workspace / "reports" / "generated"

    cli.main(generated_dir=generated_dir)

    traces = list((generated_dir / "history" / "execution-trace").glob("*.json"))
    assert len(traces) == 1
    assert "ai_quality.loop" in (generated_dir / "execution-trace.json").read_text(encoding="utf-8")
