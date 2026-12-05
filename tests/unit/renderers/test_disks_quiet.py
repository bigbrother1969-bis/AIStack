"""D2c: a rate too small to mean anything is not said, and "not growing" is not claimed from a median alone."""

from __future__ import annotations

from aistack.contracts.disk_gauge import NORMAL, DiskGauge
from aistack.i18n import translator_for
from aistack.renderers.disks import render_disk_gauges

VIDEO = "/media/Video"


def gauge(rate_hour: float | None = None, rate_day: float | None = None, known: bool = True) -> DiskGauge:
    return DiskGauge(VIDEO, 1833.59, 1500.0, NORMAL, rate_hour, None, rate_day, None, known)


def test_a_rate_per_hour_under_fifty_megabytes_is_not_said() -> None:
    assert "gauge-trend" not in render_disk_gauges((gauge(rate_hour=0.04),), translator_for("en"))
    assert "gauge-trend" not in render_disk_gauges((gauge(rate_hour=0.0),), translator_for("fr"))


def test_a_rate_per_hour_that_means_something_is_said() -> None:
    document = render_disk_gauges((gauge(rate_hour=0.3),), translator_for("fr"))

    assert "+0,3 Go/h" in document


def test_a_tiny_rate_per_day_is_not_a_growth_and_is_not_claimed_as_none() -> None:
    fr = render_disk_gauges((gauge(rate_day=0.02),), translator_for("fr"), detail=True)
    en = render_disk_gauges((gauge(rate_day=0.0),), translator_for("en"), detail=True)

    assert "pas de croissance régulière mesurée" in fr
    assert "no steady growth measured" in en
    assert "ne grossit pas" not in fr and "not growing" not in en


def test_a_rate_per_day_that_means_something_is_still_said() -> None:
    document = render_disk_gauges((gauge(rate_day=0.4),), translator_for("en"), detail=True)

    assert "+0.4 GB/day" in document
