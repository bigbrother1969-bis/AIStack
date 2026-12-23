"""
The Exposition domain of the health cockpit (`ADR-0038` § 8, X5).

What the Cloudflare tunnel lets in, set against what the owner asked for on the exposure page: every gap
`aistack.access.exposure.judge` names (a service on the Internet that is not wanted there, wanted and closed,
asked for without protection, an administration path that answers) is one finding. Built into the cockpit by
`aistack.health.domains`.

A service nobody has classed or asked for is private by construction: no rule of the tunnel names a new
container, so the catch-all answers 404 and there is no gap to report. Nothing is judged on a snapshot that is
missing, unreadable or old: the domain is then *not instrumented*, with the reason, never a false "healthy".
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path

import yaml

from aistack.access import SERVICE, service_entries
from aistack.access.exposure import (
    Exposure,
    Gap,
    Measure,
    Snapshot,
    Wishes,
    find_gaps,
    judge,
    measure_host,
    outside_entries,
)
from aistack.access.exposure_files import load_wishes, read_snapshot
from aistack.architecture.yaml.cmdb_targets_store import load_cmdb_probe_targets_yaml
from aistack.contracts.exposure_gap import (
    ADMIN_OPEN,
    EXPOSED,
    NOT_ALLOWED,
    NOT_OPEN,
    ExposureGap,
)
from aistack.contracts.finding_message import FindingMessage, MessagePart, part
from aistack.contracts.runtime_finding import CitedReading, RuntimeFinding
from aistack.contracts.undeclared import UNDECLARED
from aistack.health.cockpit import HealthDomain

DOMAIN = "Exposition"
SIGNATURE = "ADR-0038"
SOURCE = "aistack.access.exposure.judge"
# A name that answers from the Internet when it should not (or the reverse) is a deployment fault.
QUALIFICATIONS = ("OPS-0004/deployment-misconfiguration",)
# The catalog keys, spelled out whole: a search for a key finds where it is used.
KEYS = {
    EXPOSED: (
        "findings.exposure_gap.exposed.interpretation",
        "findings.exposure_gap.exposed.remediation",
    ),
    NOT_OPEN: (
        "findings.exposure_gap.not_open.interpretation",
        "findings.exposure_gap.not_open.remediation",
    ),
    NOT_ALLOWED: (
        "findings.exposure_gap.not_allowed.interpretation",
        "findings.exposure_gap.not_allowed.remediation",
    ),
    ADMIN_OPEN: (
        "findings.exposure_gap.admin_open.interpretation",
        "findings.exposure_gap.admin_open.remediation",
    ),
}
GAP_OF = {
    Gap.EXPOSED: EXPOSED,
    Gap.NOT_OPEN: NOT_OPEN,
    Gap.NOT_ALLOWED: NOT_ALLOWED,
    Gap.ADMIN_OPEN: ADMIN_OPEN,
}


def _open_paths(
    row: Exposure, snapshot: Snapshot | None, wishes: Wishes
) -> tuple[str, ...]:
    return tuple(
        path
        for path in wishes.admin_paths.get(row.entry.id, ())
        if measure_host(snapshot, row.host, path) is Measure.INTERNET
    )


def exposure_gaps(
    rows: Iterable[Exposure], snapshot: Snapshot | None, wishes: Wishes
) -> tuple[ExposureGap, ...]:
    """One reading per gap of every judged service, in the order of the rows."""

    found: list[ExposureGap] = []

    for row in rows:
        for gap in row.gaps:
            found.append(
                ExposureGap(
                    service=row.entry.id,
                    name=row.entry.name,
                    gap=GAP_OF[gap],
                    measure=row.measure.value,
                    protection=row.protection,
                    host=row.host or "",
                    paths=_open_paths(row, snapshot, wishes)
                    if gap is Gap.ADMIN_OPEN
                    else (),
                )
            )

    return tuple(found)


def _interpretation(reading: ExposureGap) -> str:
    # Only `not-allowed` can have no host: a name outside the tunnel is neither exposed, closed nor open.
    where = f"{reading.name} ({reading.host})"

    if reading.gap == EXPOSED:
        return f"{where} answers from the Internet and is not wanted there (ADR-0038)."

    if reading.gap == NOT_OPEN:
        return f"{where} is wanted on the Internet but the tunnel does not let it in (refused or no rule) (ADR-0038)."

    if reading.gap == NOT_ALLOWED:
        return (
            f"{reading.name} is asked for on the Internet but has no protection (no sign-in of its own, "
            f"not public by design): the ceiling refuses it (ADR-0038)."
        )

    return f"{where}: the administration path(s) {', '.join(reading.paths)} answer from the Internet (ADR-0038)."


def _remediation(reading: ExposureGap) -> str:
    if reading.gap == EXPOSED:
        return (
            "On the page /access/exposure, class the service and tick Internet if it should be there, "
            "otherwise leave it unticked, then run the tunnel script on the tunnel's machine."
        )

    if reading.gap == NOT_OPEN:
        return (
            "Run the tunnel script on the tunnel's machine (simulation first, word EXPOSER): it reopens the "
            "name; or untick Internet on /access/exposure if it is no longer wanted."
        )

    if reading.gap == NOT_ALLOWED:
        return (
            "On /access/exposure, give the service a protection (sign-in of its own or public by design), "
            "or untick Internet."
        )

    return (
        f"Add, above the service's rule in the tunnel configuration, a rule that refuses "
        f"{', '.join(reading.paths)} (status 403), or take the path out of admin_paths if it is public."
    )


def _parts(reading: ExposureGap) -> tuple[MessagePart, MessagePart]:
    interpretation_key, remediation_key = KEYS[reading.gap]
    paths = ", ".join(reading.paths)

    if reading.gap == NOT_ALLOWED:
        return part(interpretation_key, name=reading.name), part(remediation_key)

    where = {"name": reading.name, "host": reading.host}

    if reading.gap == ADMIN_OPEN:
        return part(interpretation_key, **where, paths=paths), part(
            remediation_key, paths=paths
        )

    return part(interpretation_key, **where), part(remediation_key)


def _message(reading: ExposureGap) -> FindingMessage:
    interpretation, remediation = _parts(reading)

    return FindingMessage(interpretation=(interpretation,), remediation=(remediation,))


def evaluate_exposure(readings: Sequence[ExposureGap]) -> tuple[RuntimeFinding, ...]:
    return tuple(
        RuntimeFinding(
            subject=reading.name,
            signature=f"{SIGNATURE}/{reading.gap}",
            interpretation=_interpretation(reading),
            remediation=_remediation(reading),
            message=_message(reading),
            confidence="Measured",
            grounding=UNDECLARED,
            evidence=(CitedReading(provider=SOURCE, reading=reading),),
            qualifications=QUALIFICATIONS,
        )
        for reading in readings
    )


def _not_instrumented(note: str) -> HealthDomain:
    return HealthDomain(name=DOMAIN, instrumented=False, note=note)


def exposure_domain(
    snapshot_path: Path,
    targets_path: Path,
    wishes_path: Path,
    now: datetime | None = None,
) -> HealthDomain:
    """
    The Exposition domain: one finding per gap between the tunnel and the owner's wishes.

    Not instrumented, with the reason, when there is no recent tunnel snapshot, when the list of services
    cannot be read, or when `exposure_owner.yml` cannot be read.
    """

    if not snapshot_path.is_file():
        return _not_instrumented(
            f"no tunnel snapshot at {snapshot_path}; exposure is not checked"
        )

    snapshot = read_snapshot(snapshot_path, now or datetime.now(timezone.utc))

    if snapshot is None:
        return _not_instrumented(
            f"the tunnel snapshot at {snapshot_path} is unreadable or older than 30 minutes; exposure is not checked"
        )

    try:
        targets = load_cmdb_probe_targets_yaml(targets_path)
    except (OSError, ValueError, yaml.YAMLError) as error:
        return _not_instrumented(
            f"the list of services is not readable ({error}); exposure is not checked"
        )

    try:
        wishes = load_wishes(wishes_path)
    except (OSError, ValueError, yaml.YAMLError) as error:
        return _not_instrumented(
            f"the exposure wishes are not readable ({error}); exposure is not checked"
        )

    entries = [entry for entry in service_entries(targets) if entry.kind == SERVICE]
    rows = judge([*entries, *outside_entries(entries, snapshot)], snapshot, wishes)

    return HealthDomain(
        name=DOMAIN,
        instrumented=True,
        findings=evaluate_exposure(exposure_gaps(find_gaps(rows), snapshot, wishes)),
    )
