"""D2b: the gauges drawn once for two pages; the health cockpit adds the trend over several days."""

from __future__ import annotations

from aistack.contracts.disk_gauge import NORMAL, DiskGauge
from aistack.health.cockpit import HealthCockpit, HealthDomain
from aistack.i18n import translator_for
from aistack.renderers.console.disks import (
    render_disk_gauges as console_render_disk_gauges,
)
from aistack.renderers.disks import render_disk_gauges
from aistack.renderers.health.html import render_html

VIDEO = "/media/Video"
COCKPIT = HealthCockpit(domains=(HealthDomain(name="Stockage", instrumented=True),))


def gauge(rate: float | None = 6.0, days: float | None = 55.0, known: bool = True) -> DiskGauge:
    return DiskGauge(VIDEO, 1833.59, 1500.0, NORMAL, None, None, rate, days, known)


def test_the_console_keeps_drawing_what_it_drew() -> None:
    t = translator_for("fr")

    assert console_render_disk_gauges((gauge(),), t) == render_disk_gauges((gauge(),), t)
    assert "gauge-long" not in render_disk_gauges((gauge(),), t)


def test_the_detail_says_the_rate_per_day_and_the_days_left() -> None:
    fr = render_disk_gauges((gauge(),), translator_for("fr"), detail=True)
    en = render_disk_gauges((gauge(),), translator_for("en"), detail=True)

    assert "Sur plusieurs jours : +6,0 Go/jour — plein dans environ 55 jours" in fr
    assert "full in about 55 days" in en and "GB/day" in en


def test_a_disk_that_grows_slowly_has_no_date_but_a_rate() -> None:
    document = render_disk_gauges((gauge(rate=0.4, days=None),), translator_for("en"), detail=True)

    assert "+0.4 GB/day" in document and "full in" not in document and "no fill foreseen within a year" in document


def test_a_flat_disk_is_said_flat_only_when_measured() -> None:
    flat = render_disk_gauges((gauge(rate=0.0, days=None),), translator_for("en"), detail=True)
    unknown = render_disk_gauges((gauge(rate=None, days=None, known=False),), translator_for("en"), detail=True)

    assert "no steady growth measured" in flat
    assert "not measured yet" in unknown and "no steady growth" not in unknown


def test_the_health_page_shows_the_disks_when_given_and_nothing_otherwise() -> None:
    with_disks = render_html(COCKPIT, disks=(gauge(),), lang="fr")
    without = render_html(COCKPIT, lang="fr")
    unmeasured = render_html(COCKPIT, disks=(), lang="fr")

    assert 'class="disk-gauges"' in with_disks and VIDEO in with_disks and "gauge-long" in with_disks
    assert ".gauge-bar {" in with_disks
    assert "disk-gauges" not in without and ".gauge-bar {" not in without
    assert "non mesurés" in unmeasured


def test_the_health_page_with_disks_is_the_same_bytes_twice() -> None:
    assert render_html(COCKPIT, disks=(gauge(),), lang="en") == render_html(COCKPIT, disks=(gauge(),), lang="en")
