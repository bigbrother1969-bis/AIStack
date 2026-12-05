"""
The gauges of the data disks, for the console (ADR-0032, slice D2).

Pure: the same disks give the same bytes, and there is no script, only a bar whose width is the percent used. The
colour is the level of the alert (green, amber, red), and the level is also written, so colour is never the only way to
read it. Numbers are rounded (percent to the unit, free space to 5 GB from 50 GB) so that the page, which is kept with
its history each time it changes, does not change at every pass for a few megabytes. Without any disk, the section says
the disks were not measured; it never shows an empty, reassuring frame.
"""

from __future__ import annotations

from aistack.contracts.disk_gauge import ALERT, CRITICAL, NORMAL, DiskGauge
from aistack.i18n import Translator
from aistack.renderers.text import escape_text

_BADGE = {NORMAL: "badge-clean", ALERT: "badge-watch", CRITICAL: "badge-alert"}
# Beyond this many hours to full, the rate is said but not the date: "full in 900 h" says nothing.
SHOW_HOURS_UNDER = 72.0


def _go(value: float) -> int:
    """Whole GB; in steps of 5 from 50 GB up."""

    return round(value) if value < 50 else round(value / 5) * 5


def _number(value: float, lang: str) -> str:
    text = str(round(value)) if value >= 10 else f"{value:.1f}"

    return text.replace(".", ",") if lang == "fr" else text


def _trend(disk: DiskGauge, t: Translator) -> str:
    if disk.rate_gb_per_hour is None:
        return ""

    rate = _number(disk.rate_gb_per_hour, t.lang)

    if disk.hours_to_full is not None and disk.hours_to_full < SHOW_HOURS_UNDER:
        return t("console.disks.trend_filling", rate=rate, hours=max(round(disk.hours_to_full), 1))

    return t("console.disks.trend_growing", rate=rate)


def _gauge(disk: DiskGauge, t: Translator) -> str:
    percent = round(disk.percent)
    free, total = _go(disk.free_gb), round(disk.total_gb)
    trend = _trend(disk, t)
    trend_html = f'<span class="gauge-trend">{escape_text(trend)}</span>' if trend else ""
    tooltip = t("console.disks.tooltip_gauge", point=disk.point, percent=percent, free=free, total=total)
    label = t(f"console.disks.level_{disk.level}")

    return f"""    <div class="gauge gauge-{disk.level}" title="{escape_text(tooltip)}">
      <div class="gauge-head"><span class="gauge-name">{escape_text(disk.point)}</span><span class="gauge-value">{percent} %</span> <span class="badge {_BADGE[disk.level]}">{escape_text(label)}</span></div>
      <div class="gauge-bar" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}" aria-label="{escape_text(tooltip)}"><div class="gauge-fill" style="width:{percent}%"></div></div>
      <div class="gauge-foot"><span>{escape_text(t("console.disks.free", free=free, total=total))}</span>{trend_html}</div>
    </div>"""


def render_disk_gauges(disks: tuple[DiskGauge, ...], t: Translator) -> str:
    """The section of the disks: one gauge each, or the note that none was measured."""

    title = escape_text(t("console.disks.title"))

    if not disks:
        return f"""<section class="disk-gauges disk-gauges-unmeasured" title="{escape_text(t("console.disks.tooltip_section"))}">
  <div class="cartouche-header"><h2>{title}</h2></div>
  <p class="gauge-note">{escape_text(t("console.disks.not_measured"))}</p>
</section>"""

    gauges = "\n".join(_gauge(disk, t) for disk in disks)

    return f"""<section class="disk-gauges" title="{escape_text(t("console.disks.tooltip_section"))}">
  <div class="cartouche-header">
    <h2>{title}</h2>
    <a class="cartouche-link" href="/boot-check/" title="{escape_text(t("console.disks.tooltip_detail"))}">{escape_text(t("console.disks.detail_link"))}</a>
  </div>
  <div class="gauge-grid">
{gauges}
  </div>
</section>"""
