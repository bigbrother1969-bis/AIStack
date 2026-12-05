"""D2b: the trend of a data disk over several days, from the samples the vigil keeps (ADR-0032)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.trend import Trend, trend_of
from aistack.boot_checks.usage import Sample, series
from aistack.contracts.disk_gauge import DiskGauge
from aistack.vigil.disk_gauges import gauges, read_gauges
from aistack.vigil.notify import State

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
VIDEO = "/media/Video"
TOTAL = 1833.59


def journal(step_gb: float, count: int = 31, point: str = VIDEO, end: float = 1500.0) -> list[Sample]:
    """A sample every 8 hours going back from `NOW`, the disk gaining `step_gb` per sample."""

    return [Sample(NOW - timedelta(hours=8 * index), point, TOTAL, end - step_gb * index) for index in range(count)]


def trends(samples: list[Sample]) -> dict[str, Trend | None]:
    definition = BootChecksDefinition()

    return {point: trend_of(points, NOW, definition.disk_trend_days, definition.disk_trend_min_days) for point, points in series(samples)}


def one(samples: list[Sample]) -> DiskGauge:
    current = Sample(NOW, VIDEO, TOTAL, 1500.0)

    return gauges(State(), (current,), NOW, BootChecksDefinition(), trends(samples))[0]


def test_a_disk_that_grows_has_a_rate_per_day_and_the_days_left() -> None:
    gauge = one(journal(2.0))

    assert gauge.trend_known is True
    assert gauge.rate_gb_per_day == pytest.approx(6.0, abs=0.1)
    assert gauge.days_to_full == pytest.approx((TOTAL - 1500.0) / 6.0, abs=1.5)


def test_a_disk_that_does_not_grow_is_known_flat_not_unknown() -> None:
    gauge = one(journal(0.0))

    assert gauge.trend_known is True
    assert gauge.rate_gb_per_day == 0.0
    assert gauge.days_to_full is None


def test_too_short_a_history_is_not_a_trend_and_not_stable_either() -> None:
    gauge = one(journal(2.0, count=3))

    assert gauge.trend_known is False
    assert gauge.rate_gb_per_day is None and gauge.days_to_full is None


def test_without_any_trend_given_the_gauge_says_nothing_of_the_long_run() -> None:
    gauge = gauges(State(), (Sample(NOW, VIDEO, TOTAL, 1500.0),), NOW, BootChecksDefinition())[0]

    assert gauge.trend_known is False


def test_read_gauges_reads_the_history_of_the_samples(tmp_path: Path) -> None:
    samples = (Sample(NOW, VIDEO, TOTAL, 1500.0),)
    found = read_gauges(
        tmp_path,
        NOW,
        load=BootChecksDefinition,
        read=lambda declared, now: samples,
        state=lambda generated: State(),
        history=lambda generated: journal(2.0),
    )

    assert len(found) == 1 and found[0].trend_known is True
    assert found[0].rate_gb_per_day == pytest.approx(6.0, abs=0.1)


def test_a_history_that_cannot_be_read_leaves_the_disk_without_a_trend(tmp_path: Path) -> None:
    samples = (Sample(NOW, VIDEO, TOTAL, 1500.0),)
    found = read_gauges(
        tmp_path,
        NOW,
        load=BootChecksDefinition,
        read=lambda declared, now: samples,
        state=lambda generated: State(),
        history=lambda generated: [],
    )

    assert len(found) == 1 and found[0].trend_known is False
