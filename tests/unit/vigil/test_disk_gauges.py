"""D2: the gauges of the data disks, as the vigil's thresholds judge them (ADR-0032)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.usage import Sample
from aistack.contracts.disk_gauge import ALERT, CRITICAL, NORMAL, DiskGauge
from aistack.vigil.disk_gauges import gauges, read_gauges
from aistack.vigil.notify import State

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
VIDEO = "/media/Video"
TOTAL = 1833.59


def disk(used: float, total: float = TOTAL, point: str = VIDEO) -> Sample:
    return Sample(NOW, point, total, used)


def one(used: float, previous: State | None = None, total: float = TOTAL) -> DiskGauge:
    return gauges(previous or State(), (disk(used, total),), NOW, BootChecksDefinition())[0]


def test_a_disk_with_room_is_normal_and_has_no_rate() -> None:
    gauge = one(1485.15)

    assert gauge.level == NORMAL
    assert round(gauge.percent) == 81
    assert round(gauge.free_gb) == 348
    assert gauge.rate_gb_per_hour is None and gauge.hours_to_full is None


def test_the_levels_are_those_of_the_alert() -> None:
    assert one(1655).level == ALERT
    assert one(1800).level == CRITICAL


def test_the_hysteresis_keeps_the_level_the_vigil_kept() -> None:
    between = 0.87 * TOTAL

    assert one(between).level == NORMAL
    assert one(between, State(disk_levels={VIDEO: ALERT})).level == ALERT


def test_the_rate_comes_from_the_readings_the_vigil_keeps() -> None:
    recent = {VIDEO: [[(NOW - timedelta(minutes=15 * step)).isoformat(), 1500.0 - 20 * step] for step in range(8, 0, -1)]}
    gauge = one(1500.0, State(disk_recent=recent))

    assert gauge.rate_gb_per_hour is not None and gauge.rate_gb_per_hour > 0
    assert gauge.hours_to_full == pytest.approx(gauge.free_gb / gauge.rate_gb_per_hour)


def test_a_disk_that_does_not_grow_has_no_rate() -> None:
    recent = {VIDEO: [[(NOW - timedelta(minutes=15 * step)).isoformat(), 1500.0] for step in range(8, 0, -1)]}

    assert one(1500.0, State(disk_recent=recent)).rate_gb_per_hour is None


def test_one_gauge_per_disk_in_the_order_read() -> None:
    found = gauges(State(), (disk(100, 500, "/media/A"), disk(100, 500, "/media/B")), NOW, BootChecksDefinition())

    assert [gauge.point for gauge in found] == ["/media/A", "/media/B"]


def test_a_gauge_cannot_have_an_unknown_level_or_no_size() -> None:
    with pytest.raises(ValueError):
        DiskGauge(VIDEO, 100.0, 10.0, "fine")

    with pytest.raises(ValueError):
        DiskGauge(VIDEO, 0.0, 0.0, NORMAL)


def test_the_percent_never_leaves_zero_to_a_hundred() -> None:
    assert DiskGauge(VIDEO, 100.0, 120.0, CRITICAL).percent == 100.0
    assert DiskGauge(VIDEO, 100.0, 120.0, CRITICAL).free_gb == 0.0


def test_read_gauges_uses_the_definition_the_state_and_the_disks(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    def read(points: tuple[str, ...], now: datetime) -> tuple[Sample, ...]:
        seen["points"], seen["now"] = points, now

        return (disk(1655),)

    found = read_gauges(tmp_path, NOW, load=BootChecksDefinition, read=read, state=lambda directory: State())

    assert [gauge.level for gauge in found] == [ALERT]
    assert seen == {"points": (), "now": NOW}


def test_read_gauges_says_nothing_rather_than_stop_when_the_disks_cannot_be_read(tmp_path: Path) -> None:
    def broken(points: tuple[str, ...], now: datetime) -> tuple[Sample, ...]:
        raise OSError("no /proc")

    assert read_gauges(tmp_path, NOW, load=BootChecksDefinition, read=broken, state=lambda directory: State()) == ()
