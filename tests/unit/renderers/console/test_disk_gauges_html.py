"""D2: the gauges in the console page: pure HTML and CSS, one bar per disk, never a reassuring empty frame."""

from __future__ import annotations

from aistack.contracts.console_link import LAN, ConsoleLink
from aistack.contracts.disk_gauge import ALERT, CRITICAL, NORMAL, DiskGauge
from aistack.i18n import translator_for
from aistack.renderers.console.disks import render_disk_gauges
from aistack.renderers.console.html import render_html

VIDEO = "/media/Video"
LINK = ConsoleLink(name="Selection UI", description="Sélection", url="http://GIGABYTE:8181", scope=LAN)


def gauge(used: float = 1485.15, level: str = NORMAL, rate: float | None = None, hours: float | None = None, point: str = VIDEO) -> DiskGauge:
    return DiskGauge(point, 1833.59, used, level, rate, hours)


def test_a_disk_shows_its_percent_its_free_space_and_its_level_in_words() -> None:
    document = render_disk_gauges((gauge(),), translator_for("fr"))

    assert VIDEO in document
    assert "81 %" in document
    assert "350 Go libres sur 1834 Go" in document
    assert 'style="width:81%"' in document
    assert "gauge-normal" in document and "badge-clean" in document and ">normal<" in document


def test_the_colour_follows_the_level_and_the_level_is_written() -> None:
    watch = render_disk_gauges((gauge(1655, ALERT),), translator_for("fr"))
    ring = render_disk_gauges((gauge(1800, CRITICAL),), translator_for("fr"))

    assert "gauge-alert" in watch and "badge-watch" in watch and "à surveiller" in watch
    assert "gauge-critical" in ring and "badge-alert" in ring and "critique" in ring


def test_the_bar_is_a_meter_for_screen_readers() -> None:
    document = render_disk_gauges((gauge(),), translator_for("fr"))

    assert 'role="meter"' in document and 'aria-valuenow="81"' in document


def test_a_rate_is_said_with_the_hours_to_full_when_they_are_few() -> None:
    document = render_disk_gauges((gauge(1700, ALERT, rate=42.4, hours=3.2),), translator_for("fr"))

    assert "+42 Go/h — plein dans environ 3 h" in document


def test_far_from_full_only_the_rate_is_said() -> None:
    document = render_disk_gauges((gauge(rate=5.5, hours=200.0),), translator_for("fr"))

    assert "+5,5 Go/h" in document
    assert "plein dans" not in document


def test_without_a_rate_nothing_is_said_about_the_trend() -> None:
    assert "gauge-trend" not in render_disk_gauges((gauge(),), translator_for("fr"))


def test_the_free_space_is_rounded_so_the_page_does_not_change_at_every_pass() -> None:
    first = render_disk_gauges((gauge(1485.15),), translator_for("fr"))
    second = render_disk_gauges((gauge(1486.0),), translator_for("fr"))

    assert first == second


def test_english() -> None:
    document = render_disk_gauges((gauge(1700, ALERT, rate=42.4, hours=3.2),), translator_for("en"))

    assert "Data disks" in document and "to watch" in document
    assert "+42 GB/h — full in about 3 h" in document


def test_no_disk_measured_is_said_and_never_shown_as_fine() -> None:
    document = render_disk_gauges((), translator_for("fr"))

    assert "non mesurés" in document
    assert "gauge-fill" not in document and "badge-clean" not in document


def test_a_disk_name_is_escaped() -> None:
    document = render_disk_gauges((gauge(point="/media/<b>x</b>"),), translator_for("fr"))

    assert "<b>" not in document
    assert "&lt;b&gt;" in document


def test_the_console_carries_the_gauges_when_given_and_not_otherwise() -> None:
    assert '<section class="disk-gauges' not in render_html((LINK,))
    assert '<section class="disk-gauges' in render_html((LINK,), disks=(gauge(),))
    assert "non mesurés" in render_html((LINK,), disks=())


def test_the_console_with_gauges_stays_deterministic_and_script_free() -> None:
    document = render_html((LINK,), disks=(gauge(),))

    assert document == render_html((LINK,), disks=(gauge(),))
    assert "<script" not in document
    assert document.index('<section class="disk-gauges') < document.index('<main class="links">')
