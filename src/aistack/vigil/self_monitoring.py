"""
Self-monitoring of AIStack's own render pipeline (CADRAGE
2026-11-29-auto-detection-pannes-pipeline-rendu, point 7):
`console_render` and `health_render` are the two renders a person
depends on to see anything at all, and until now nothing said when one
of them stopped working — a raised exception inside either was
swallowed (`docker/entrypoint.sh`'s `|| true` around `console_render` at
start-up) or merely printed to the vigil's own log (`aistack.cli.vigil`'s
`_run`), with no durable trace anywhere.

The vigil now records every pass of each watched render to one state
file, `self-monitoring.json`, independently of whichever render is or
isn't currently producing a page — `/self-monitoring/` reads it without
depending on `console_render`/`health_render` having succeeded even
once. A module with no prior record at all starts exactly like one
whose very first check already failed: "never succeeded since the last
start" needs no separate case (decision 5) — the first failing check is
already indistinguishable from a later one, and the state only ever
moves forward from there.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aistack.contracts.runtime_finding import MatchedLine, RuntimeFinding
from aistack.contracts.runtime_observation import LogEntry
from aistack.generators.history import write_view

DEFAULT_PATH = Path("reports/generated/self-monitoring.json")

# The two renders a person depends on to see anything at all — the only
# ones this watches (decision 2): `declarations_observe` or
# `ai_quality.loop` failing is not the console going stale.
WATCHED = ("aistack.cli.console_render", "aistack.cli.health_render")


def read_state(path: Path = DEFAULT_PATH) -> dict[str, dict[str, Any]]:
    """Every watched module's current record; `{}` when the file is absent or unreadable —
    never raises, since a watch that cannot be read must not stop the page that reads it."""

    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def advance(previous: dict[str, Any] | None, ok: bool, detail: str, now: str) -> dict[str, Any]:
    """One module's new record: `since` only moves when the status itself changes,
    so the page can say how long a failure (or a clean run) has held."""

    since = now
    if previous is not None and bool(previous.get("ok")) == ok:
        since = str(previous.get("since") or now)

    return {"ok": ok, "at": now, "since": since, "detail": "" if ok else detail}


def record(
    module: str, ok: bool, detail: str, now: str, path: Path = DEFAULT_PATH
) -> dict[str, dict[str, Any]]:
    """Advance `module`'s record and persist the whole state file in one write
    (`write_view`: atomic, no history — this is the pass's own current reading,
    not something to keep a trail of). Returns the state as written."""

    state = read_state(path)
    state[module] = advance(state.get(module), ok, detail, now)
    write_view(json.dumps(state, indent=2, ensure_ascii=False) + "\n", path)
    return state


def failing(state: dict[str, dict[str, Any]]) -> tuple[str, ...]:
    """The watched modules currently not ok, in `WATCHED`'s own order. A module
    absent from `state` (never checked yet) counts as ok: there is nothing yet
    to call a failure."""

    return tuple(module for module in WATCHED if not state.get(module, {}).get("ok", True))


def finding(module: str, module_state: dict[str, Any]) -> RuntimeFinding:
    """One failing module, as a `RuntimeFinding` for the AI Runtime — the same
    shape `aistack.web.boot_check._control_finding` builds for one control in
    anomaly, here for a render that has stopped producing a page at all."""

    lines = (module_state.get("detail") or "").splitlines() or ["(aucun détail capté)"]
    since = module_state.get("since") or ""

    return RuntimeFinding(
        subject=f"self_monitoring:{module}",
        signature="FDN-point7/self_monitoring",
        interpretation=f"{module} ne produit plus de page depuis {since}",
        remediation="corrige ce qui empêche ce rendu de se terminer, puis relance-le",
        confidence="failing",
        grounding="le constat de la vigile sur ce rendu",
        evidence=tuple(
            MatchedLine(LogEntry(offset=index, text=line)) for index, line in enumerate(lines) if line
        ),
    )
