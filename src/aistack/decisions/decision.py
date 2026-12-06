"""A decision about one finding, and what it does to the finding.

A finding is named by a `ref` that stays the same from one pass to the next:
`security:<key>` (the key of the security assessment), `boot_checks:<host>:<control>`
(a morning control in anomaly) or `cockpit:<key>` (a finding of the health cockpit,
`<domain>::<subject>::<kind>`). The `rank` is the finding's gravity on its own scale,
a number that only grows with the gravity: the caller maps its words to numbers, this
module never learns them.

Three decisions exist:

- `snooze`: set aside for 1, 7 or 30 days, then shown again.
- `done`: the owner fixed it by hand; hidden for two passes of the vigil, shown again
  if the next pass still sees it.
- `accept`: wanted on purpose, with a reason; hidden, but reviewed after 90 days.

Whatever the decision, a finding whose rank rose above the one decided on is shown again:
a decision is about what was seen, not about the subject for ever. Nothing here writes
anywhere and nothing reads a clock: the caller says what time it is.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

SNOOZE = "snooze"
ACCEPT = "accept"
DONE = "done"
KINDS = (SNOOZE, ACCEPT, DONE)

SNOOZE_DAYS = (1, 7, 30)
REVIEW_DAYS = 90
DONE_MINUTES = 30
# A set-aside decision that ran out is kept this long for the list of what was set aside, then forgotten.
KEEP_EXPIRED_DAYS = 7

# What a finding looks like to the owner.
VISIBLE = "visible"
SET_ASIDE = "set_aside"
# Accepted long ago: shown again, to confirm (accept again) or to withdraw.
DUE = "due"


class NotAcceptable(ValueError):
    """The finding is too grave to be called wanted: it can only be set aside."""


def _aware(moment: datetime, what: str) -> None:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError(f"{what} must carry a time zone")


@dataclass(frozen=True)
class Decision:
    """What was decided, by whom, when, and until when."""

    ref: str
    kind: str
    rank: int
    by: str
    at: datetime
    until: datetime
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.ref.strip():
            raise ValueError("a decision names the finding it is about")

        if self.kind not in KINDS:
            raise ValueError(f"unknown decision {self.kind!r}; known: {', '.join(KINDS)}")

        if self.rank < 0:
            raise ValueError(f"a rank is not negative: {self.rank}")

        _aware(self.at, "the moment of the decision")
        _aware(self.until, "the end of the decision")

        if self.until <= self.at:
            raise ValueError("a decision ends after it was taken")


def snooze(ref: str, rank: int, days: int, by: str, now: datetime) -> Decision:
    """Set the finding aside for `days` (one of `SNOOZE_DAYS`)."""

    if days not in SNOOZE_DAYS:
        raise ValueError(f"a finding is set aside for {', '.join(str(d) for d in SNOOZE_DAYS)} days, not {days}")

    _aware(now, "now")
    return Decision(ref, SNOOZE, rank, by, now, now + timedelta(days=days))


def done(ref: str, rank: int, by: str, now: datetime) -> Decision:
    """The owner fixed it: hide it until the vigil has passed twice."""

    _aware(now, "now")
    return Decision(ref, DONE, rank, by, now, now + timedelta(minutes=DONE_MINUTES))


def accept(ref: str, rank: int, reason: str, by: str, now: datetime, acceptable: bool = True) -> Decision:
    """The finding is wanted. A reason is required; a grave finding (`acceptable` false) cannot be accepted."""

    if not acceptable:
        raise NotAcceptable(f"{ref} is too grave to be accepted: it can only be set aside")

    if not reason.strip():
        raise ValueError("accepting a finding needs a reason")

    _aware(now, "now")
    return Decision(ref, ACCEPT, rank, by, now, now + timedelta(days=REVIEW_DAYS), reason.strip())


def state(decision: Decision | None, rank: int, now: datetime) -> str:
    """`VISIBLE`, `SET_ASIDE`, or `DUE` (accepted, its review date has passed)."""

    _aware(now, "now")

    if decision is None or rank > decision.rank:
        return VISIBLE

    if now < decision.until:
        return SET_ASIDE

    return DUE if decision.kind == ACCEPT else VISIBLE


def states(
    findings: Iterable[tuple[str, int]],
    decisions: Mapping[str, Decision],
    now: datetime,
) -> dict[str, str]:
    """`ref -> state` for the findings of one pass, each given as `(ref, rank)`."""

    return {ref: state(decisions.get(ref), rank, now) for ref, rank in findings}


def prune(decisions: Mapping[str, Decision], now: datetime) -> dict[str, Decision]:
    """Forget what ran out more than `KEEP_EXPIRED_DAYS` ago; accepted findings are never forgotten here."""

    _aware(now, "now")
    limit = timedelta(days=KEEP_EXPIRED_DAYS)

    return {
        ref: decision
        for ref, decision in decisions.items()
        if decision.kind == ACCEPT or now - decision.until <= limit
    }
