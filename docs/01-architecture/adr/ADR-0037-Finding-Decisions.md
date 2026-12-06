---
artifact:
  id: ADR-0037
  title: Decisions on findings (set aside, deliberately accepted, done)
  type: ADR
  semantic_type: ADR
  domain: Architecture
  criticality: C2
  confidence: Declared
  version: 1.1
  status: Accepted
  owner: Architecture
  created: 2026-12-06
  updated: 2026-12-06

relations:
  references:
    - ADR-0027
    - ADR-0028
    - ADR-0033
    - ADR-0036
---

# ADR-0037 — Decisions on findings (set aside, deliberately accepted, done)

## Status

Accepted, 2026-12-06, by the owner, once delivered (M0 to M3, A1, A2).
Proposed the same day: scope and choices decided then ("Je valide", after the
proposal in `CADRAGE-2026-12-06-decisions-sur-les-constats.md`).

## Context

The simplified console (`ADR-0033`) shows the findings of each gauge, and a
finding that a person has understood and does not mean to act on (a wear
reading on a disk that is to be replaced, a port opened on purpose) comes
back at every pass, with no way to treat it, to put it aside for a while or
to say that it is wanted. The owner asked for a mechanism that handles them
"intelligently".

## Decision

### 1. Three decisions, on a finding, never on a gauge

- **Set aside** for 1, 7 or 30 days: the finding leaves the counts and the
  list, and comes back when the time is up. Open to every signed-in person.
- **Deliberately accepted** ("c'est voulu"): hidden, with a reason, and
  brought back for review after 90 days. Administrators only
  (`ADMIN_ACTION`). A finding of the gravest level cannot be accepted.
- **Done**: hidden for 30 minutes, two passes of the vigil, the time for the
  next pass to confirm it. If it is still there, it comes back.

### 2. It comes back if it gets worse — measured by gravity, not by figures

A decision is taken at a gravity (`rank`, an integer: for security,
information 0, watch 1, fix 2, urgent 3; for the boot checks, the order of
their levels). The finding is visible again as soon as its rank is above the
one decided. The evidence is deliberately not compared: it holds numbers that
change at every pass (47 duplicates, then 52), and comparing them would bring
the finding back for nothing.

### 3. Where it is kept

`finding-decisions.json` in `generated_dir`, beside the arrivals' decisions
(`arrivals-decisions.json`, `ADR-0026`), and an append-only journal
`finding-decisions.jsonl` (who decided what, when, and the withdrawals). The
module is `src/aistack/decisions/`: a pure part (`decision.py`, no clock, no
disk) and the store (`store.py`, atomic write, tolerant reading). A bad file
or a bad entry is skipped, never raised: a finding is then shown, which is
the safe side.

### 4. The same subject for the same finding

A decision is attached to the finding's `subject`. The boot checks'
subjects are made uniform (`boot_checks:<host>:<control>`) so that the same
finding carries the same reference on the console, the cockpit and the
boot-check page.

### 5. An opinion of the AI, never a decision (M3)

On the click of an administrator, under a finding that could be called
wanted, the local AI is asked whether it looks like something done on
purpose. Its answer is one of three closed words (`likely`, `unlikely`,
`unknown`, written in English on a line of their own) and a reason in the
reader's language; an answer that does not follow the format reads as
`unknown`, never as `likely`. It is shown beside the finding as an opinion
("c'est toi qui décides") and records nothing: "c'est voulu" stays a
decision of the administrator alone. A finding of the gravest level is not
asked about, and the same finding is asked once.

### 6. What the vigil tells (A1)

What is set aside is not told: a finding to fix or urgent set aside is not
sent at once and a finding to watch is left out of the day's message; a
finding of the health cockpit set aside is not told when it appears, and the
morning summary leaves out the controls of this machine that are set aside.
The finding stays recorded as present, so that it comes back in the
messages, as one that went and came back, when its decision ends. The disk
alerts (`ADR-0032`, D1) are not concerned: a disk that fills is never set
aside.

### 7. Wanted on a port: the line, not the write (A2)

On the page of what is set aside, an administrator who called a port wanted
is shown the line to add to `declared_ports` in `config/security.yml`, with
the reason given as its purpose. Nothing is written: see the consequence on
declarations below.

## Implementation state

| Step | State |
|---|---|
| M0 — the decisions module and its store | done — 2026-12-06 |
| M1 — the simplified console: set aside, done, wanted, the page of what is set aside | done — 2026-12-06 |
| M2 — the counts, the cockpit and the boot-check page follow the decisions | done — 2026-12-06 |
| M3 — the opinion of the AI, beside the finding, never a decision | done — 2026-12-06 |
| A1 — the vigil does not tell what is set aside | done — 2026-12-06 |
| A2 — the line of `security.yml` shown under a wanted port | done — 2026-12-06 |

## Consequences

- `src/aistack/decisions/store.py` writes to disk outside a transaction, on
  purpose: declared exempt in `scripts/ghe_audit.py` (`EXEMPT_WRITES`), on the
  same basis as `arrivals/state.py` and the other screen and service states
  (`ADR-0027` § 11) — what it writes is the screen's own state (what a person
  put aside, with a date), not knowledge that a change must govern, and one
  transaction trace per click would say nothing the journal does not.
- A decision hides a finding from the console and the counts; it never
  removes it from the collection, from the history or from what the AI engine
  reads (`ADR-0028`): the finding stays observed.
- Deliberate acceptance is not a security declaration: it does not change
  what `config/security.yml` declares. Declaring a thing as expected stays a
  governed declaration, through its own route.
- Delivery was in steps: the module and its store (M0), the simplified console
  (M1), the counts, the cockpit and the boot-check page (M2), the AI's opinion
  (M3), then the vigil's notifications (A1) and the line of `security.yml` (A2).

## Open Points

None — ready for implementation.
