"""
What the vigil tells Gotify about the data disks (ADR-0032, slice D1).

The disks are read now, at each pass (every 15 minutes), the way `boot_checks.usage` reads them; the journal of
samples (one every 7 hours) is for the trend, not for this. A finding of the start-up checks does not ring by itself
(ADR-0032, B6); the capacity of a disk is the one exception, because a disk that fills in a few hours cannot wait for
the summary of the next morning (the incident of 2026-12-04: `/media/Video` went from 90 % to full in about 11 hours).

Three levels per disk, told once each time the level rises, and once when the disk is back to normal:

- **alert**: at or above `data_disk_percent`, or at or under `data_disk_free_gb` GB free, or full within
  `data_disk_rate_hours` hours at the rate of the last two hours; shows (Gotify priority 5);
- **critical**: at or above `data_disk_critical_percent`, or at or under `data_disk_critical_free_gb` GB free; rings
  (priority 8);
- **normal**: back under `data_disk_recovery_percent` and over `data_disk_recovery_free_gb` GB free. Between the
  alert and the recovery levels nothing is said again (hysteresis).

A threshold in GB free only judges a disk of at least four times that size: a 50 GB volume is never "under 200 GB free".
A message that Gotify does not take is tried again at the next pass (the vigil does not keep the state then).
The first pass of a fresh install only notes the levels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.usage import Sample
from aistack.vigil.notify import Event, State

NORMAL = "normal"
ALERT = "alert"
CRITICAL = "critical"

# The readings kept per disk (at most) and what the rate of filling is read from.
KEPT_POINTS = 16
KEPT_FOR = timedelta(hours=4)
RATE_WINDOW = timedelta(hours=2)
RATE_MIN_SPAN = timedelta(minutes=45)
RATE_MIN_POINTS = 4
# A GB threshold judges a disk at least this many times bigger than it.
SIZE_FACTOR = 4


@dataclass(frozen=True)
class Outcome:
    events: list[Event]
    levels: dict[str, str]
    recent: dict[str, list[list[Any]]] = field(default_factory=dict)


def _free(sample: Sample) -> float:
    return max(sample.total - sample.used, 0.0)


def _percent(sample: Sample) -> float:
    return 100.0 * sample.used / sample.total if sample.total > 0 else 0.0


def _big(total: float, threshold_gb: int) -> bool:
    return total >= SIZE_FACTOR * threshold_gb


def _points(raw: Any, now: datetime) -> list[tuple[datetime, float]]:
    found: list[tuple[datetime, float]] = []

    for item in raw or []:
        try:
            moment = datetime.fromisoformat(str(item[0]))
            used = float(item[1])
        except (ValueError, TypeError, IndexError):
            continue

        moment = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)

        if moment <= now and now - moment <= KEPT_FOR:
            found.append((moment, used))

    return sorted(found)[-KEPT_POINTS:]


def _rate(points: list[tuple[datetime, float]], now: datetime) -> float | None:
    """GB per hour over the last two hours; `None` without enough readings or when the disk is not growing."""

    window = [point for point in points if now - point[0] <= RATE_WINDOW]

    if len(window) < RATE_MIN_POINTS:
        return None

    span = window[-1][0] - window[0][0]

    if span < RATE_MIN_SPAN:
        return None

    rate = (window[-1][1] - window[0][1]) / (span.total_seconds() / 3600)

    return rate if rate > 0 else None


def _filling_fast(sample: Sample, rate: float | None, definition: BootChecksDefinition) -> float | None:
    """Hours before the disk is full, when that is under `data_disk_rate_hours` and the disk is already short of room."""

    if rate is None:
        return None

    free = _free(sample)
    short = min(definition.data_disk_rate_free_gb, 0.25 * sample.total)

    if free >= short:
        return None

    hours = free / rate

    return hours if hours < definition.data_disk_rate_hours else None


def _level(sample: Sample, before: str, fast: float | None, definition: BootChecksDefinition) -> str:
    percent, free = _percent(sample), _free(sample)
    free_gb_applies = _big(sample.total, definition.data_disk_free_gb)
    critical_free_applies = _big(sample.total, definition.data_disk_critical_free_gb)

    if percent >= definition.data_disk_critical_percent or (
        critical_free_applies and free <= definition.data_disk_critical_free_gb
    ):
        return CRITICAL

    if percent >= definition.data_disk_percent or (free_gb_applies and free <= definition.data_disk_free_gb) or fast is not None:
        return ALERT

    recovered = percent < definition.data_disk_recovery_percent and (
        not free_gb_applies or free > definition.data_disk_recovery_free_gb
    )

    return ALERT if before != NORMAL and not recovered else NORMAL


def _event(t: Callable[..., str], sample: Sample, level: str, before: str, rate: float | None, fast: float | None) -> Event | None:
    values = {"point": sample.point, "percent": round(_percent(sample)), "free": round(_free(sample))}

    if level == CRITICAL and before != CRITICAL:
        return Event("disk", t("notify.event.disk_critical", **values), urgent=True)

    if level == ALERT and before == NORMAL:
        if fast is not None and rate is not None:
            return Event("disk", t("notify.event.disk_rate", rate=round(rate), hours=max(round(fast), 1), free=values["free"], point=sample.point))

        return Event("disk", t("notify.event.disk_alert", **values))

    if level == NORMAL and before != NORMAL:
        return Event("disk", t("notify.event.disk_recovered", **values))

    return None


def events(
    t: Callable[..., str],
    previous: State,
    samples: tuple[Sample, ...],
    now: datetime,
    definition: BootChecksDefinition,
) -> Outcome:
    """The disk events of this pass, the level kept for each disk and its latest readings."""

    levels = dict(previous.disk_levels)
    recent: dict[str, list[list[Any]]] = {}
    found: list[Event] = []

    if not definition.data_disk_alerts:
        return Outcome([], previous.disk_levels, previous.disk_recent)

    for sample in samples:
        points = _points(previous.disk_recent.get(sample.point), now) + [(now, sample.used)]
        rate = _rate(points, now)
        fast = _filling_fast(sample, rate, definition)
        before = levels.get(sample.point, NORMAL)
        level = _level(sample, before, fast, definition)
        event = _event(t, sample, level, before, rate, fast)

        if event is not None and previous.known:
            found.append(event)

        levels[sample.point] = level
        recent[sample.point] = [[moment.isoformat(timespec="seconds"), used] for moment, used in points[-KEPT_POINTS:]]

    # A disk that is not read this time keeps its level, and its readings for as long as they are recent.
    for point, kept in previous.disk_recent.items():
        if point not in recent:
            old = _points(kept, now)

            if old:
                recent[point] = [[moment.isoformat(timespec="seconds"), used] for moment, used in old]

    return Outcome(found, levels, recent)
