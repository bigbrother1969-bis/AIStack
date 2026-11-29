---
artifact:
  id: ADR-0036
  title: Boot Actions (level 2 of the autonomy axis — restart a failed unit)
  type: ADR
  semantic_type: ADR
  domain: Architecture
  criticality: C2
  confidence: Declared
  version: 1.0
  status: Proposed
  owner: Architecture
  created: 2026-11-29
  updated: 2026-11-29

relations:
  references:
    - ADR-0027
    - ADR-0032
---

# ADR-0036 — Boot Actions (level 2 of the autonomy axis — restart a failed unit)

## Status

Proposed, 2026-11-29, by the owner. Scope and choices decided the same day
(`CADRAGE-2026-11-29-premiere-action-ia-redemarrer-unite-systemd.md`).

## Context

While reading the `/boot-check/` page live (`ADR-0032`) and watching the AI
engine explain a failed unit the start-up checks had already found
(`recours-collecte.service`, to fix since 2026-11-28), the owner restated an
earlier intention: the AI should be able to work on problems automatically
and autonomously once the person has given it the go-ahead. This is level 2
of the autonomy axis set on 2026-11-26 — **Propose: an action from a closed
catalogue, validated with one click by the person, with a journal and a way
back** — the step before level 3 ("act alone"), reached only once a level is
measured reliable, never on intention.

The first catalogue action chosen (`AskUserQuestion`, 2026-11-29) is the
narrowest one the live case already illustrates: **restarting a systemd unit
AIStack has itself found failed.**

### The architectural fact this ADR turns on

AIStack's web application container holds no privilege on the host at all.
The only component that runs as root on the machine is `aistack-boot-facts`
(`ADR-0032` § 5, the exception `ADR-0027` § 11 records for it), and its own
docstring commits it to one thing: *"It reads and never acts: the commands it
can run are the closed list `COMMANDS` below."* Bending that script to also
execute an action would break a guarantee already documented for everything
else it collects (failed units, containers, the `DOCKER-USER` chain, the
previous boot, the UPS, the Raspberry's disk, kernel errors, database-recovery
logs). A second, separate, root-level component is needed for acting —
symmetrical to `aistack-boot-facts` but writing instead of reading:
`aistack-boot-actions`.

`src/aistack/boot_checks/controls.py::_failed_units` already reads
`facts.failed_units` — the list `aistack-boot-facts` itself wrote into
`boot-facts.json` — to build the "Unités en échec" / "Failed units" control.
That same list is the guard the host-side component revalidates against
before it acts; the unit name the browser sends is never trusted on its own.

The volume `${AISTACK_DATA_DIR:-./data}:/app/reports/generated`
(`docker-compose.yml`) is already mounted both in the container and visible
on the host — `boot-facts.json` already lives there. No new mount is needed
for the request/result channel this ADR adds.

## Decision

### 1. The channel: a request file, watched by a path unit

The container writes a request file into a shared directory
(`reports/generated/boot-actions/`); a host-side `.path` unit
(`aistack-boot-actions.path`) triggers a oneshot `.service`
(`aistack-boot-actions.service`) whenever a new `request-*.json` appears, the
same shape as `aistack-boot-facts` and its timer — no new port, no socket.

Format, fixed:

- `request-<uuid>.json`: `{"action": "restart_unit", "unit": "<name>", "requested_by": "<subject>", "requested_at": "<iso>"}`, written by the web application.
- `result-<uuid>.json`: `{"status": "ok" | "refused" | "error", "detail": "<text>", "finished_at": "<iso>"}`, written by `aistack-boot-actions`.

### 2. The host always revalidates; it never trusts the request

`aistack-boot-actions` never acts on the request's say-so alone. Before
running anything it reads `systemctl --failed` itself — the same source
`failed_units` is built from — and refuses any unit absent from that fresh
read. It reads the same source again after acting, to say whether the unit
is actually clear. The AI engine that explains a failed unit on
`/boot-check/` is never consulted here and could not be: this script reads
no AI answer and no log, only `systemctl`'s own two fixed reads, against a
closed catalogue of commands (`ACTIONS` in `src/aistack/boot_actions.py`,
one entry today: `restart_unit`) and a validated unit-name shape
(`_UNIT_NAME`) — never a shell, never a name built from what a log or a file
says.

A request older than `STALE_AFTER` (2 minutes) is dropped unanswered rather
than acted on late and by surprise — the web side has already stopped
waiting for it. Request/result pairs are pruned after `PRUNE_AFTER` (1 day),
so the directory stays bounded, the same "bounded by age" principle as
`boot_checks.history`.

### 3. The UI: a separate "Appliquer" button, after reading the suggestion

A button distinct from "Demander à l'IA" (CN7), shown only on an anomalous
`failed_units` row, for admins only (`ADMIN_ACTION`, the same guard the
`POST .../ask/...` route and `/security` already use). It never reuses what
the AI engine answered to decide the action — the action is a fact fixed by
the code (the catalogue's one entry today), and the AI still never executes
anything.

### 4. Result: wait a few seconds, then show it

The `POST /boot-check/apply/<control>` route writes the request and polls
for the matching result file (200 ms interval) for up to 10 seconds, then
shows the outcome — `ok`, `refused`, `error`, or, past the 10 seconds,
`timeout`, which is not necessarily a failure: it only means no answer
reached the web side in time.

### 5. Traceability: in `/boot-check/`'s own history

A new line per executed action (who requested it, when, which unit, the
outcome) in `src/aistack/boot_checks/action_history.py` — a journal
deliberately kept separate from the existing state-transition journal
(`boot_checks.history`, which has one meaning already and is not overloaded
with "action executed" entries), merged into the same displayed list at
render time, sorted by timestamp. No separate screen.

### 6. Scope: MSI only for this first chantier

The companion host (the Raspberry) is left out until this mechanism is
measured reliable here first — consistent with the axis's own principle
("moving to the next level rests on measurements, not on intention") and
with how observability (o0 through o7) advanced in steps.

## Consequences

- A second root-level component is added to the MSI, alongside
  `aistack-boot-facts`: `aistack-boot-actions`, its `.service` and its
  `.path` unit, installed the same way (manual install, documented here, not
  by `scripts/install.sh`).
- `src/aistack/boot_actions.py`, `src/aistack/boot_checks/actions.py` and
  `src/aistack/boot_checks/action_history.py` write to disk outside a
  transaction, on purpose: declared exempt in `scripts/ghe_audit.py`
  (`EXEMPT_WRITES`), on the same basis as `aistack-boot-facts` and
  `boot_checks/state.py` — what they write is the service's own state
  (a request, its result, the action journal), never a person's knowledge.
- The closed catalogue has one entry; adding a second (for instance
  restarting a stopped Docker container, considered and set aside for this
  first chantier) is a decision of its own, not an automatic extension.
- Level 3 of the autonomy axis ("act alone") is not opened by this ADR —
  every action still waits for the person's own click.

## Open Points

None — ready for implementation.
