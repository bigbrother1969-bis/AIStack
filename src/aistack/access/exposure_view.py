"""
What the exposure page shows, as plain data (`ADR-0038` § 7, X3).

No web, no files: the access table, the tunnel snapshot (or `None`) and the owner's wishes in, the sections the
template draws out. Every text goes through `t`, with literal keys so the catalog test sees them all.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from aistack.access.exposure import (
    Exposure,
    Gap,
    Measure,
    Snapshot,
    Wishes,
    find_gaps,
    judge,
    measure_host,
)
from aistack.access.model import SERVICE, Table

Translate = Callable[..., str]

MEASURE_KEYS = {
    Measure.INTERNET: "access.exposure.measure.internet",
    Measure.PRIVATE: "access.exposure.measure.private",
    Measure.ABSENT: "access.exposure.measure.absent",
    Measure.OFF_TUNNEL: "access.exposure.measure.off_tunnel",
    Measure.OTHER: "access.exposure.measure.other",
    Measure.NOT_MEASURED: "access.exposure.measure.not_measured",
}
GAP_KEYS = {
    Gap.EXPOSED: "access.exposure.gap.exposed",
    Gap.NOT_OPEN: "access.exposure.gap.not_open",
    Gap.NOT_ALLOWED: "access.exposure.gap.not_allowed",
    Gap.ADMIN_OPEN: "access.exposure.gap.admin_open",
}


def _row(exposure: Exposure, t: Translate, gaps_known: bool) -> dict[str, Any]:
    return {
        "id": exposure.entry.id,
        "label": exposure.entry.name,
        "host": exposure.host or exposure.entry.url,
        "own": t("access.exposure.own_yes")
        if exposure.own_account
        else t("access.exposure.own_no"),
        "measure": exposure.measure.value,
        "measure_label": t(MEASURE_KEYS[exposure.measure]),
        "wanted": t("access.exposure.wanted_internet")
        if exposure.wanted
        else t("access.exposure.wanted_private"),
        "gaps": [t(GAP_KEYS[gap]) for gap in exposure.gaps] if gaps_known else [],
        "differs": bool(exposure.gaps) and gaps_known,
        "judged": exposure.judged and gaps_known,
    }


def build_view(
    table: Table,
    snapshot: Snapshot | None,
    wishes: Wishes,
    t: Translate,
    *,
    wishes_ok: bool = True,
) -> dict[str, Any]:
    """
    The page's data. When the wishes could not be read, or there is no recent snapshot, no gap is computed:
    nothing is judged on what is not known.
    """

    judged = wishes_ok and snapshot is not None

    entries = [row.entry for row in table.rows if row.entry.kind == SERVICE]
    exposures = {item.entry.id: item for item in judge(entries, snapshot, wishes)}
    sections: list[dict[str, Any]] = []

    for category, rows in table.grouped(SERVICE):
        sections.append(
            {
                "title": category or t("access.category.unclassified"),
                "rows": [_row(exposures[row.entry.id], t, judged) for row in rows],
            }
        )

    hosts = {item.host for item in exposures.values() if item.host}
    outside: list[dict[str, str]] = []

    if snapshot is not None:
        seen: set[str] = set()

        for rule in snapshot.rules:
            if (
                not rule.hostname
                or rule.path
                or rule.hostname in hosts
                or rule.hostname in seen
            ):
                continue

            seen.add(rule.hostname)
            measure = measure_host(snapshot, rule.hostname)
            outside.append(
                {
                    "host": rule.hostname,
                    "measure": measure.value,
                    "measure_label": t(MEASURE_KEYS[measure]),
                }
            )

    return {
        "sections": sections,
        "outside": outside,
        "measured": snapshot is not None,
        "when": snapshot.collected_at.strftime("%Y-%m-%d %H:%M UTC")
        if snapshot is not None
        else "",
        "public": sum(
            1 for item in exposures.values() if item.measure is Measure.INTERNET
        ),
        "gaps": len(find_gaps(exposures.values())) if judged else 0,
        "wishes_ok": wishes_ok,
    }
