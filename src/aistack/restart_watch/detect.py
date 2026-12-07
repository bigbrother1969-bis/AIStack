from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from aistack.restart_watch.facts import ContainerFacts

UNHEALTHY = "unhealthy"
STALE_NETWORK = "stale_network"
PROBE_FAILED = "probe_failed"
LEFT_BEHIND = "left_behind"

# A provider that started within this many seconds of its dependent is the
# same boot, not a restart after it.
STALE_MARGIN_SECONDS = 2.0

# The watch never restarts itself: it would end the very process acting.
ALWAYS_LEFT_ALONE = frozenset({"aistack-restart-watch"})

# A stopped container was left behind by a start when it stopped no later
# than this long after the watch began: it was down when Docker came up, or
# its start failed with the others. One that stops later is the owner's
# `docker stop` or its own exit.
LEFT_BEHIND_GRACE_SECONDS = 300.0

# The restart policies that say "this one should run". `no` is a container
# started on demand; `on-failure` says nothing about a clean exit.
SHOULD_RUN_POLICIES = frozenset({"always", "unless-stopped"})


@dataclass(frozen=True)
class Stuck:
    """A container judged stuck, and why (one or more reasons)."""

    name: str
    reasons: tuple[str, ...]


def find_stuck(
    facts: Sequence[ContainerFacts],
    failed_probes: Collection[str] = (),
    never: Collection[str] = (),
    left_before: datetime | None = None,
    left_between: tuple[datetime, datetime] | None = None,
) -> tuple[Stuck, ...]:
    """
    The containers that are stuck, by four signs (ADR-0025 § 2, § 7 and § 8).

    - `unhealthy`: its own healthcheck says so. Docker only says it after
      the start period, so a container still starting is never named.
    - `stale_network`: it shares another container's network and that
      provider was started *after* it — it holds a namespace that no
      longer exists, and nothing in its own state shows it.
    - `probe_failed`: the owner declared a probe for it (it has no
      healthcheck) and the probe got no answer.
    - `left_behind`: it is stopped, its restart policy says it should run
      (`always`, `unless-stopped`), and it stopped no later than
      `left_before` — the moment the watch began plus a short grace. One
      that stops while the watch runs is the owner's wish or the restart
      policy's business. `left_before=None` judges no stopped container.
      `left_between` is the other reach, after an apt run: a container that
      stopped between its two moments (ADR-0025 § 8).
    """

    by_name = {item.name: item for item in facts}
    skipped = set(never) | ALWAYS_LEFT_ALONE
    stuck: list[Stuck] = []

    for item in facts:
        if item.name in skipped:
            continue

        if not item.running:
            if _left_behind(item, left_before, left_between):
                stuck.append(Stuck(item.name, (LEFT_BEHIND,)))

            continue

        reasons: list[str] = []

        if item.health == "unhealthy":
            reasons.append(UNHEALTHY)

        provider = by_name.get(item.network_provider or "")

        if (
            provider is not None
            and provider.running
            and provider.started_at is not None
            and item.started_at is not None
            and (provider.started_at - item.started_at).total_seconds() > STALE_MARGIN_SECONDS
        ):
            reasons.append(STALE_NETWORK)

        if item.name in failed_probes and not item.has_healthcheck:
            reasons.append(PROBE_FAILED)

        if reasons:
            stuck.append(Stuck(item.name, tuple(reasons)))

    return tuple(sorted(stuck, key=lambda item: item.name))


def _left_behind(
    item: ContainerFacts,
    left_before: datetime | None,
    left_between: tuple[datetime, datetime] | None = None,
) -> bool:
    """Stopped (`exited`, with an end date), its policy says it should run, and it stopped in one of the two reaches."""

    finished = item.finished_at

    if item.status != "exited" or item.restart_policy not in SHOULD_RUN_POLICIES or finished is None:
        return False

    if left_before is not None and finished <= left_before:
        return True

    return left_between is not None and left_between[0] <= finished <= left_between[1]
