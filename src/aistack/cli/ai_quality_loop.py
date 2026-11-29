"""
`python -m aistack.cli.ai_quality_loop` — one pass of the quality loop
(CADRAGE 2026-11-29, boucle-qualite-reponses-ia, decision 3): judge every
subject's current reasoning-history round not yet judged, and retry the
ones found wanting while a redéclenchement remains.

The Runtime executes the `ai_quality.loop` Task. Run by the vigil every
pass (`aistack.cli.vigil`'s `RENDERS`), never on its own schedule — one
caller, `ai_quality.loop`, `internal_only` in `ai_policy.yml` like every
other unattended, vigil-driven call.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from aistack.kernel.runtime import KernelRuntime, Request
from aistack.kernel.tracing import FileTraceRepository
from aistack.tasks.ai_quality_loop import AiQualityLoopTask

DEFAULT_GENERATED_DIR = Path("reports/generated")


def main(generated_dir: Path = DEFAULT_GENERATED_DIR) -> int:
    runtime = KernelRuntime.boot(
        trace_repository=FileTraceRepository(output_path=generated_dir / "execution-trace.json")
    )
    request = Request(
        request_id=str(uuid.uuid4()),
        task_id=AiQualityLoopTask.task_id,
        payload={"generated_dir": str(generated_dir)},
    )

    data = runtime.execute(request).observation.data

    if data["evaluated"]:
        print(
            f"ai_quality_loop: {data['evaluated']} judged — "
            f"{data['relevant']} relevant, {data['needs_review']} needs_review, "
            f"{data['off_topic']} off_topic, {data['unreachable']} unreachable "
            f"({data['retried']} retried, {data['gave_up']} gave up)",
            flush=True,
        )
    else:
        print("ai_quality_loop: nothing new to judge", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
