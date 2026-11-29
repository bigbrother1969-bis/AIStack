from __future__ import annotations

from dataclasses import asdict
from functools import partial
from pathlib import Path

from aistack.ai_runtime.call_journal import AI_QUALITY_LOOP, journaled
from aistack.ai_runtime.quality_loop import run_quality_loop
from aistack.i18n import default_languages
from aistack.kernel.execution import Observation, ObservationContext, Request
from aistack.troubleshooting.guide import ask_managed


class AiQualityLoopTask:
    """
    One vigil pass of the quality loop (`ai_quality.loop`, CADRAGE
    2026-11-29, boucle-qualite-reponses-ia): judge every subject's
    current reasoning-history round not yet judged, and retry the ones
    found wanting while a redéclenchement remains (decision 5).

    Reads and writes only `reports/generated/ai-reasoning/` — no
    provider, no host to read, so it is built with none (`ADR-0027` § 7).
    Nothing secret passes through the request, which carries no payload
    of its own: `generated_dir` lets a caller point it at another
    directory, the data directory as everywhere else.

    Returns an Observation of the pass's own tally, for the command to
    print.
    """

    task_id = "ai_quality.loop"
    task_name = "AI quality loop"

    def execute(self, request: Request) -> Observation:
        generated_dir = Path(request.payload.get("generated_dir", "reports/generated"))
        output_dir = generated_dir / "ai-reasoning"
        journal_dir = generated_dir / "ai-calls"

        ask = journaled(partial(ask_managed, AI_QUALITY_LOOP), AI_QUALITY_LOOP, journal_dir)
        language = default_languages().reference
        result = run_quality_loop(ask, language, output_dir)

        return Observation(
            context=ObservationContext(
                request_id=request.request_id,
                component_type="task",
                component_id=self.task_id,
                operation="execute",
            ),
            data=dict(asdict(result)),
        )
