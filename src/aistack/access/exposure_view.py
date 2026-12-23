"""
What the exposure page shows, as plain data (`ADR-0038` § 7, X3).

No web, no files: the access table, the tunnel snapshot (or `None`) and the owner's wishes in, the sections the
template draws out. Every text goes through `t`, with literal keys so the catalog test sees them all.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from aistack.access.exposure import (
    PROTECTION_DESIGN,
    PROTECTION_NONE,
    PROTECTION_OWN,
    Exposure,
    Gap,
    Measure,
    Snapshot,
    Wishes,
    find_gaps,
    judge,
    measure_host,
)
from aistack.access.exposure_form import CLASSES, class_name, internet_name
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
PROTECTION_KEYS = {
    PROTECTION_NONE: "access.exposure.protection.none",
    PROTECTION_OWN: "access.exposure.protection.own",
    PROTECTION_DESIGN: "access.exposure.protection.design",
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
        "internet_field": internet_name(exposure.entry.id),
        "class_field": class_name(exposure.entry.id),
        "asked": exposure.asked,
        "protection": exposure.protection,
        "classes": [(value, t(PROTECTION_KEYS[value])) for value in CLASSES],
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
    status: str = "",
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
        "status": status,
        "can_script": snapshot is not None and wishes_ok,
    }


def script_inputs(
    exposures: Iterable[Exposure], snapshot: Snapshot | None, wishes: Wishes
) -> tuple[list[str], list[str], list[tuple[str, str]]] | None:
    """
    The names the generated script must open, close and guard; `None` without a recent snapshot (the script
    would work blind). Only names under a zone the tunnel already serves are taken: a service on another domain
    or an address is not the tunnel's business.
    """

    if snapshot is None:
        return None

    zones = {
        ".".join(rule.hostname.split(".")[-2:])
        for rule in snapshot.rules
        if rule.hostname
    }
    public: set[str] = set()
    private: set[str] = set()

    for item in exposures:
        host = item.host

        if (
            not host
            or ".".join(host.split(".")[-2:]) not in zones
            or item.measure is Measure.OFF_TUNNEL
        ):
            continue

        (public if item.wanted else private).add(host)

    guards = [
        (item.host, path)
        for item in exposures
        if item.host in public
        for path in wishes.admin_paths.get(item.entry.id, ())
    ]

    return sorted(public), sorted(private - public), guards
