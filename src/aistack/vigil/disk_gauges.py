"""
The data disks as the console shows them (ADR-0032, slice D2).

The same reading and the same thresholds as the alert of D1 (`disk_notify`): the colour of a gauge is the level the
vigil would tell Gotify, so the console and the phone never say two different things. The level uses the one the vigil
kept for the disk (the hysteresis), and the rate comes from the readings it keeps (every pass, 15 minutes, for four
hours). Without enough readings there is no rate, and none is said.

A disk that cannot be read is not shown as fine: the page says the disks were not measured.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import yaml

from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.load import load_boot_checks_yaml
from aistack.boot_checks.trend import Trend, trend_of
from aistack.boot_checks.usage import Sample, read_history, read_samples, series
from aistack.config import configured
from aistack.contracts.disk_gauge import NORMAL, DiskGauge
from aistack.vigil.disk_notify import _filling_fast, _free, _level, _points, _rate
from aistack.vigil.notify import State, read_state

BOOT_CHECKS = configured(Path(__file__).resolve().parents[1] / "boot_checks" / "definitions" / "boot_checks.yml")


def gauges(
    previous: State,
    samples: tuple[Sample, ...],
    now: datetime,
    definition: BootChecksDefinition,
    trends: dict[str, Trend | None] | None = None,
) -> tuple[DiskGauge, ...]:
    """One gauge per disk read, in the order of the samples."""

    found = []

    for sample in samples:
        points = _points(previous.disk_recent.get(sample.point), now) + [(now, sample.used)]
        rate = _rate(points, now)
        fast = _filling_fast(sample, rate, definition)
        level = _level(sample, previous.disk_levels.get(sample.point, NORMAL), fast, definition)
        hours = _free(sample) / rate if rate else None

        trend = (trends or {}).get(sample.point)

        found.append(
            DiskGauge(
                sample.point,
                sample.total,
                sample.used,
                level,
                rate,
                hours,
                trend.rate if trend is not None else None,
                trend.days_to_full if trend is not None else None,
                trend is not None,
            )
        )

    return tuple(found)


def _load() -> BootChecksDefinition:
    return load_boot_checks_yaml(BOOT_CHECKS)


def read_gauges(
    generated: Path,
    now: datetime,
    load: Callable[[], BootChecksDefinition] = _load,
    read: Callable[[tuple[str, ...], datetime], tuple[Sample, ...]] = read_samples,
    state: Callable[[Path], State] = read_state,
    history: Callable[[Path], list[Sample]] = read_history,
) -> tuple[DiskGauge, ...]:
    """The gauges now, or none when the disks cannot be read: the console then says "not measured"; it never stops."""

    try:
        definition = load()

        kept = series(history(generated))
        trends = {
            point: trend_of(points, now, definition.disk_trend_days, definition.disk_trend_min_days) for point, points in kept
        }

        return gauges(state(generated), read(definition.usage_points, now), now, definition, trends)
    except (OSError, ValueError, yaml.YAMLError):
        return ()
