"""
The gauges of the data disks, for the pages that show them (ADR-0032, slices D2 and D2b).

Shared by the console and the health cockpit: renderers do not import each other, so the one drawing of a gauge lives
here, beside `text` and `nav`. Pure: the same disks give the same bytes, and there is no script, only a bar whose width
is the percent used. The colour is the level of the alert (green, amber, red), and the level is also written, so colour
is never the only way to read it. Numbers are rounded (percent to the unit, free space to 5 GB from 50 GB) so that a page,
which is kept with its history each time it changes, does not change at every pass for a few megabytes. Without any
disk, the section says the disks were not measured; it never shows an empty, reassuring frame.

With `detail` (the health cockpit), each gauge adds one line, the trend over several days that the morning checks use
(a robust line through the samples the vigil keeps): the rate per day and the days left, or that the history is not long
enough yet. A trend that is not measured is never said as "stable".
"""

from __future__ import annotations

from aistack.contracts.disk_gauge import ALERT, CRITICAL, NORMAL, DiskGauge
from aistack.i18n import Translator
from aistack.renderers.text import escape_text

_BADGE = {NORMAL: "badge-clean", ALERT: "badge-watch", CRITICAL: "badge-alert"}
# Beyond this many hours to full, the rate is said but not the date: "full in 900 h" says nothing.
SHOW_HOURS_UNDER = 72.0
# Under these rates (GB per hour, GB per day) a disk is not growing in any way worth saying: "+0,0 GB/h" says nothing.
MIN_HOURLY_RATE = 0.05
MIN_DAILY_RATE = 0.05

# What a page without the console's own style needs to draw the section (the console carries the same rules itself).
DISK_GAUGES_STYLE = """\
.disk-gauges {
  border: 1px solid #dde4ed; border-radius: 8px; padding: 1rem 1.2rem;
  margin-bottom: 1.4rem; background: #ffffff;
}
.disk-gauges .cartouche-header { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.disk-gauges h2 { margin: 0; font-size: 1.1rem; }
.disk-gauges .cartouche-link { font-size: .85rem; color: #1f6feb; text-decoration: none; }
.disk-gauges .cartouche-link:hover { text-decoration: underline; }
.gauge-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 1rem; margin-top: .8rem;
}
.gauge-head { display: flex; align-items: baseline; gap: .5rem; flex-wrap: wrap; font-size: .92rem; }
.gauge-name { font-weight: 600; color: #16335c; }
.gauge-value { margin-left: auto; font-weight: 600; }
.gauge-bar {
  height: .7rem; margin: .4rem 0; border-radius: 999px; background: #eef0f3; overflow: hidden;
}
.gauge-fill { height: 100%; border-radius: 999px; }
.gauge-normal .gauge-fill { background: #1f6d43; }
.gauge-alert .gauge-fill { background: #8a6100; }
.gauge-critical .gauge-fill { background: #9c2b2b; }
.gauge-foot { display: flex; justify-content: space-between; gap: .6rem; flex-wrap: wrap; font-size: .82rem; color: #5b6b7d; }
.gauge-trend { font-weight: 600; }
.gauge-long { margin: .2rem 0 0; font-size: .82rem; color: #5b6b7d; }
.gauge-note { margin: .6rem 0 0; font-size: .9rem; color: #5b6b7d; }\
"""


def _go(value: float) -> int:
    """Whole GB; in steps of 5 from 50 GB up."""

    return round(value) if value < 50 else round(value / 5) * 5


def _number(value: float, lang: str) -> str:
    text = str(round(value)) if value >= 10 else f"{value:.1f}"

    return text.replace(".", ",") if lang == "fr" else text


def _trend(disk: DiskGauge, t: Translator) -> str:
    if disk.rate_gb_per_hour is None or disk.rate_gb_per_hour < MIN_HOURLY_RATE:
        return ""

    rate = _number(disk.rate_gb_per_hour, t.lang)

    if disk.hours_to_full is not None and disk.hours_to_full < SHOW_HOURS_UNDER:
        return t("console.disks.trend_filling", rate=rate, hours=max(round(disk.hours_to_full), 1))

    return t("console.disks.trend_growing", rate=rate)


def _long_trend(disk: DiskGauge, t: Translator) -> str:
    """The trend over several days, said in one line; not enough history is said as such, never as "stable"."""

    if not disk.trend_known or disk.rate_gb_per_day is None:
        return t("console.disks.long_unknown")

    if disk.rate_gb_per_day < MIN_DAILY_RATE:
        return t("console.disks.long_flat")

    rate = _number(disk.rate_gb_per_day, t.lang)

    if disk.days_to_full is not None:
        return t("console.disks.long_filling", rate=rate, days=max(round(disk.days_to_full), 1))

    return t("console.disks.long_growing", rate=rate)


def _gauge(disk: DiskGauge, t: Translator, detail: bool) -> str:
    percent = round(disk.percent)
    free, total = _go(disk.free_gb), round(disk.total_gb)
    trend = _trend(disk, t)
    trend_html = f'<span class="gauge-trend">{escape_text(trend)}</span>' if trend else ""
    tooltip = t("console.disks.tooltip_gauge", point=disk.point, percent=percent, free=free, total=total)
    label = t(f"console.disks.level_{disk.level}")
    long_html = (
        f'\n      <p class="gauge-long" title="{escape_text(t("console.disks.tooltip_long"))}">{escape_text(_long_trend(disk, t))}</p>'
        if detail
        else ""
    )

    return f"""    <div class="gauge gauge-{disk.level}" title="{escape_text(tooltip)}">
      <div class="gauge-head"><span class="gauge-name">{escape_text(disk.point)}</span><span class="gauge-value">{percent} %</span> <span class="badge {_BADGE[disk.level]}">{escape_text(label)}</span></div>
      <div class="gauge-bar" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}" aria-label="{escape_text(tooltip)}"><div class="gauge-fill" style="width:{percent}%"></div></div>
      <div class="gauge-foot"><span>{escape_text(t("console.disks.free", free=free, total=total))}</span>{trend_html}</div>{long_html}
    </div>"""


def render_disk_gauges(disks: tuple[DiskGauge, ...], t: Translator, detail: bool = False) -> str:
    """The section of the disks: one gauge each, or the note that none was measured."""

    title = escape_text(t("console.disks.title"))

    if not disks:
        return f"""<section class="disk-gauges disk-gauges-unmeasured" title="{escape_text(t("console.disks.tooltip_section"))}">
  <div class="cartouche-header"><h2>{title}</h2></div>
  <p class="gauge-note">{escape_text(t("console.disks.not_measured"))}</p>
</section>"""

    gauges = "\n".join(_gauge(disk, t, detail) for disk in disks)

    return f"""<section class="disk-gauges" title="{escape_text(t("console.disks.tooltip_section"))}">
  <div class="cartouche-header">
    <h2>{title}</h2>
    <a class="cartouche-link" href="/boot-check/" title="{escape_text(t("console.disks.tooltip_detail"))}">{escape_text(t("console.disks.detail_link"))}</a>
  </div>
  <div class="gauge-grid">
{gauges}
  </div>
</section>"""
