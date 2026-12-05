from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from aistack.api_keys import read_store
from aistack.architecture.yaml import load_infrastructure_topology_yaml
from aistack.boot_checks.catalogue import circumstances, evaluate_extra, settled_since
from aistack.boot_checks.choice import ASK_SECONDS, Ask, Choice, decide, wants_engine
from aistack.boot_checks.controls import (
    Reading,
    RestoreGap,
    RestoreReading,
    evaluate,
    evaluate_companion,
)
from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.disks import DiskReading, read_disks
from aistack.boot_checks.downloads import read_downloads
from aistack.boot_checks.excerpts import excerpts_for
from aistack.boot_checks.expiry import ExpiryReading, read_expiries
from aistack.boot_checks.explain import explain, markers, standing
from aistack.boot_checks.facts import BootFacts, read_facts_file
from aistack.boot_checks.frieze import (
    Moment,
    before,
    declaration_moments,
    docker_moments,
    host_moments,
    journal_moments,
    start_moment,
    window_start,
)
from aistack.boot_checks.history import Retention, read_history
from aistack.boot_checks.load import load_boot_checks_yaml
from aistack.boot_checks.monitor import MonitorReading, read_monitors
from aistack.boot_checks.recurrence import RecurrenceReading, read_recurrence
from aistack.boot_checks.report import EXIT, companion_suggestion, describe, suggestion
from aistack.boot_checks.state import (
    Incident,
    Verdict,
    judge,
    judge_silent,
    read_verdict,
    unknown,
    write_usage,
    write_verdict,
)
from aistack.boot_checks.systems import SystemsReading, read_systems
from aistack.boot_checks.usage import UsageReading, read_samples, series
from aistack.config import PACKAGE_ROOT, configured
from aistack.history import every_version
from aistack.hosts.records import TracedHost, load_hosts_declaration, read_all
from aistack.kernel.execution import Observation, ObservationContext, Request
from aistack.providers.docker.events_history import read_recent_docker_events

DEFAULT_GENERATED_DIR = "reports/generated"
DEFAULT_TOPOLOGY = configured(PACKAGE_ROOT / "architecture" / "definitions" / "infrastructure_topology.yml")
# Where the host unit aistack-boot-facts writes, under the data directory.
HOST_DIR = "boot-host"
# The folder, under a companion's directory of hosts.yml, where its own host unit's facts arrive (ADR-0020's push).
COMPANION_DIR = "boot"

DEFAULT_DEFINITION = configured(PACKAGE_ROOT / "boot_checks" / "definitions" / "boot_checks.yml")


def cockpit_readings(hostname: str) -> tuple[Reading, Reading]:
    """What the health cockpit says of the disks (OPS-0005) and of the backups (OPS-0006) on this host."""

    from aistack.health.domains import backup_domain, storage_domain

    def read(build) -> Reading:  # type: ignore[no-untyped-def]
        try:
            domain = build(hostname)
        except Exception as error:  # a provider may fail in many ways; the control says it was not read
            return Reading(False, 0, f"not read: {type(error).__name__}")

        return Reading(domain.instrumented, len(domain.findings), domain.note)

    return read(storage_domain), read(backup_domain)


class BootCheckTask:
    """
    Judge how the host started (`boot.check`, ADR-0032 slice B2).

    Reads the facts the host unit `aistack-boot-facts` wrote, judges them
    against `boot_checks.yml` (and, unless told not to, what the health
    cockpit says of the disks and the backups) and writes the verdict as
    `boot-check.json`. Read-only on every host: it changes nothing but its
    own verdict. The payload says where the facts and the verdict are
    (`generated_dir`, default `reports/generated`; `facts_dir`, default
    `<generated_dir>/boot-host`), which declaration to read (`definition`),
    and whether to read the cockpit (`cockpit`), write nothing (`dry_run`)
    or only suggest a declaration from the facts (`suggest`).

    Returns an Observation of plain values: the overall status, the
    anomalies, the text to print and the exit code that says how it went.
    """

    task_id = "boot.check"
    task_name = "Start-up checks"

    def execute(self, request: Request) -> Observation:
        payload = request.payload
        generated_dir = Path(payload.get("generated_dir", DEFAULT_GENERATED_DIR))
        facts_dir = Path(payload.get("facts_dir", generated_dir / HOST_DIR))
        now = datetime.now(timezone.utc)
        facts, note = read_facts_file(facts_dir, now)
        data: dict[str, object] = {"overall": "unknown", "anomalies": 0, "text": note, "exit_code": EXIT["unknown"]}

        definition = load_boot_checks_yaml(Path(payload.get("definition", DEFAULT_DEFINITION)))
        companions = _companion_folders(generated_dir, payload.get("hosts")) if definition.companions else []

        if payload.get("suggest"):
            if facts is not None:
                text = suggestion(facts)
                names = _monitors(generated_dir)

                if names is not None and names.reachable:
                    text += "\nexpected_monitors: [" + ", ".join(sorted(names.monitors)) + "]"

                shown = _companion_facts(companions, definition, now)

                if shown:
                    text += "\ncompanion_mounts:\n" + "\n".join(companion_suggestion(name, found) for name, found in shown)

                data.update(text=text, exit_code=0)
        else:
            started = time.monotonic()

            if facts is None:
                verdict = unknown(now, note)
            else:
                storage, backup = cockpit_readings(_hostname()) if payload.get("cockpit", True) else (None, None)
                monitors = _monitors(generated_dir)
                found = circumstances(facts, definition)
                previous = read_verdict(generated_dir)
                ask = _engine(payload)
                settled = settled_since(facts, definition, now)
                base = evaluate(facts, definition, now, storage, backup, monitors, _disks(generated_dir), _systems(generated_dir), _usage(generated_dir, definition, now), _restore(now) if payload.get("cockpit", True) else None, _expiry(definition) if payload.get("cockpit", True) else None, _recurrence(generated_dir, definition, now), read_downloads(definition, now))

                # One budget for everything asked of the engine: the vigil stops a pass at 300 s.
                deadline = time.monotonic() + ASK_SECONDS
                dry = bool(payload.get("dry_run"))

                def judged(choice: Choice) -> Verdict:
                    results = [*base, *evaluate_extra(choice.controls, facts, definition, backup, settled)]
                    made = judge(results, facts, now, previous, found, choice.controls, choice.by, choice.reason)

                    return replace(made, explanations=standing(results, previous, facts.boot_id, now)[0], incidents=_before(made.incidents, definition, generated_dir, facts, now))

                if wants_engine(found, definition, ask, previous, facts.boot_id, now):
                    # The engine may take minutes: the verdict of the rules is written first, so a pass cut short still says how the start looks.
                    first = judged(decide(found, base, definition, None, previous, facts.boot_id, now))

                    if not dry:
                        write_verdict(generated_dir, first, keep=_keep(definition))

                    verdict = judged(decide(found, base, definition, ask, None, facts.boot_id, now, max(deadline - time.monotonic(), 0.0)))
                else:
                    verdict = judged(decide(found, base, definition, ask, previous, facts.boot_id, now))

                kept, todo = standing(list(verdict.results), previous, facts.boot_id, now)

                if todo and ask is not None and definition.ai_enabled:
                    # Questions written before they are asked: a pass cut short leaves them, and nothing is asked again at once.
                    if not dry:
                        write_verdict(generated_dir, replace(verdict, explanations=(*kept, *markers(todo, now))), keep=_keep(definition))

                    asked = explain(todo, found, list(verdict.results), ask, now, max(deadline - time.monotonic(), 0.0), excerpts=lambda result: excerpts_for(result, facts.booted_at))
                    verdict = replace(verdict, explanations=(*kept, *asked))

            verdict = replace(verdict, took=round(time.monotonic() - started, 1))

            if not payload.get("dry_run"):
                write_verdict(generated_dir, verdict, keep=_keep(definition))

            others = _judge_companions(companions, definition, now, generated_dir, bool(payload.get("dry_run")))
            status = _worse(verdict.overall, others)
            text = "\n".join([describe(verdict), *(describe(other, name) for name, other in others)])

            data = {
                "overall": status,
                "anomalies": verdict.anomalies + sum(other.anomalies for _, other in others),
                "text": text,
                "exit_code": EXIT[status],
                "verdict": asdict(verdict),
                "companions": {name: asdict(other) for name, other in others},
            }

        return Observation(
            context=ObservationContext(
                request_id=request.request_id,
                component_type="task",
                component_id=self.task_id,
                operation="execute",
            ),
            data=data,
        )


def _engine(payload: Mapping[str, Any]) -> Ask | None:
    """The call to the AI engine of the house: given by the caller (tests), or built when `ai` is asked; `None` otherwise."""

    given = payload.get("ask")

    if callable(given):
        return given

    if not payload.get("ai"):
        return None

    from functools import partial

    from aistack.ai_runtime.call_journal import BOOT_CHECKS, journaled
    from aistack.troubleshooting.guide import ask_managed

    return journaled(partial(ask_managed, BOOT_CHECKS), BOOT_CHECKS)


KUMA_URL = "AISTACK_KUMA_URL"
KUMA_KEY = "AISTACK_KUMA_API_KEY"


def _monitors(generated_dir: Path) -> MonitorReading | None:
    """What Uptime Kuma says, when its address and an API key are set (Settings, or the environment); `None` when they are not."""

    stored = read_store(generated_dir)
    url = stored.get(KUMA_URL) or os.environ.get(KUMA_URL, "")
    key = stored.get(KUMA_KEY) or os.environ.get(KUMA_KEY, "")

    if not url or not key:
        return None

    return read_monitors(url, key)


SCRUTINY_URL = "AISTACK_SCRUTINY_URL"


def _disks(generated_dir: Path) -> DiskReading | None:
    """What Scrutiny says of the disks, when its address is set (Settings, or the environment); `None` when it is not."""

    url = read_store(generated_dir).get(SCRUTINY_URL) or os.environ.get(SCRUTINY_URL, "")

    return read_disks(url) if url else None


def _expiry(definition: BootChecksDefinition) -> ExpiryReading | None:
    """When the declared certificates and domains end; nothing declared, nothing asked (no network use for nothing)."""

    if not definition.certificates and not definition.domains:
        return None

    return read_expiries(definition.certificates, definition.domains)


def _restore(now: datetime) -> RestoreReading:
    """What the restore tests (OPS-0009) say: the declared ones, each replaced by the scheduled test's outcome when that is newer."""

    from aistack.contracts.pra_test_gap import FAILED_REASON, STALE, UNTESTED
    from aistack.health.domains import SOURCES
    from aistack.pra.scheduled import with_scheduled
    from aistack.pra.yaml import load_pra_tests_yaml
    from aistack.runtime.pra_test_gap import find_pra_test_gaps

    if not SOURCES.pra_tests.exists():
        return RestoreReading(declared=False)

    try:
        readings, thresholds = load_pra_tests_yaml(SOURCES.pra_tests)
        readings = with_scheduled(readings)
    except (ValueError, OSError) as error:
        return RestoreReading(reason=f"the restore test definition cannot be read ({str(error)[:80]})")

    names = {UNTESTED: "untested", FAILED_REASON: "failed", STALE: "stale"}
    gaps = tuple(
        RestoreGap(gap.reading.service, names.get(gap.reason, "stale"), gap.reading.tested_at, gap.max_age_days)
        for gap in find_pra_test_gaps(readings, thresholds.thresholds)
    )

    return RestoreReading(tests=len(readings), gaps=gaps)


def _usage(generated_dir: Path, definition: BootChecksDefinition, now: datetime) -> UsageReading:
    """The data disks of this host now, and the series of samples kept for them (O4b)."""

    current = read_samples(definition.usage_points, now)

    return UsageReading(current, series(write_usage(generated_dir, current, now, definition.usage_days)))


def _recurrence(generated_dir: Path, definition: BootChecksDefinition, now: datetime) -> RecurrenceReading:
    """What came back, read from this machine's journal of verdicts (O3)."""

    return read_recurrence(read_history(generated_dir), now, definition.recurrence_days, definition.recurrence_starts)


def _before(incidents: tuple[Incident, ...], definition: BootChecksDefinition, generated_dir: Path, facts: BootFacts, now: datetime) -> tuple[Incident, ...]:
    """The frieze of each incident that has none yet (O8), built from what was recorded in the hours before it began."""

    todo = [item for item in incidents if item.before is None]
    since = window_start((item.first_seen for item in todo), definition)

    if since is None:
        return incidents

    journal = read_history(generated_dir)
    common = [*_recorded(generated_dir, since), *start_moment(facts.booted_at, facts.previous_boot_clean)]
    built = {}

    for item in todo:
        opened = datetime.fromisoformat(item.first_seen) if item.first_seen else now
        built[item.control] = before(opened, [*common, *journal_moments(journal, skip=item.control)], definition.frieze_hours, definition.frieze_events)

    return tuple(replace(item, before=built[item.control]) if item.before is None else item for item in incidents)


def _recorded(generated_dir: Path, since: datetime) -> list[Moment]:
    """What AIStack already keeps and a frieze may use: the Docker events, what the traced machines recorded, the declarations written from screens. A source that cannot be read adds nothing."""

    found: list[Moment] = []

    try:
        found += docker_moments(read_recent_docker_events(since, generated_dir / "docker-events" / "docker-events.json"))
    except (OSError, ValueError):
        pass

    try:
        records = read_all(load_hosts_declaration(generated_dir))
        found += host_moments((item.host, [event for _, event in item.events]) for item in records)
    except (OSError, ValueError, AttributeError):
        pass

    try:
        entries = []

        for observation in every_version(generated_dir, "declaration-change"):
            if observation.observed_at >= since:
                entries.append(json.loads(observation.read()))

        found += declaration_moments(entry for entry in entries if isinstance(entry, dict))
    except (OSError, ValueError):
        pass

    return found


def _keep(definition: BootChecksDefinition) -> Retention:
    return Retention(definition.history_days, definition.history_events)


def _systems(generated_dir: Path) -> SystemsReading | None:
    """What Beszel says of its machines, with the account of the architecture page; `None` when there is no Beszel or no account."""

    try:
        connection = load_infrastructure_topology_yaml(DEFAULT_TOPOLOGY).beszel
    except (OSError, ValueError, yaml.YAMLError):
        return None

    if connection is None:
        return None

    stored = read_store(generated_dir)
    email = stored.get(connection.email_env) or os.environ.get(connection.email_env, "")
    password = stored.get(connection.password_env) or os.environ.get(connection.password_env, "")

    return read_systems(connection.url, email, password) if email and password else None


def _companion_folders(generated_dir: Path, hosts_file: object = None) -> list[TracedHost]:
    """The traced hosts that push start-up facts (a `boot` folder); a host with none is not judged."""

    try:
        hosts = load_hosts_declaration(generated_dir, Path(str(hosts_file)) if hosts_file else None).hosts
    except (OSError, ValueError, yaml.YAMLError):
        return []

    return [host for host in hosts if (host.directory / COMPANION_DIR).is_dir()]


def _companion_facts(hosts: list[TracedHost], definition: BootChecksDefinition, now: datetime) -> list[tuple[str, BootFacts]]:
    found = []

    for host in hosts:
        facts, _ = read_facts_file(host.directory / COMPANION_DIR, now, timedelta(minutes=definition.companion_silent_minutes))

        if facts is not None:
            found.append((host.name, facts))

    return found


def _judge_companions(
    hosts: list[TracedHost], definition: BootChecksDefinition, now: datetime, generated_dir: Path, dry_run: bool
) -> list[tuple[str, Verdict]]:
    """Each companion's verdict, in a file of its own; one whose name is not a plain one is left out and said by the log."""

    verdicts = []
    silent = timedelta(minutes=definition.companion_silent_minutes)

    for host in hosts:
        facts, note = read_facts_file(host.directory / COMPANION_DIR, now, silent)
        results = evaluate_companion(host.name, facts, note, definition, now)

        try:
            previous = read_verdict(generated_dir, host.name)
            verdict = (
                judge_silent(results, now, previous) if facts is None else judge(results, facts, now, previous)
            )

            if not dry_run:
                write_verdict(generated_dir, verdict, host.name, _keep(definition))
        except ValueError:
            continue

        verdicts.append((host.name, verdict))

    return verdicts


def _worse(status: str, others: list[tuple[str, Verdict]]) -> str:
    """The worst status of the machine and its companions, for the exit code."""

    order = ["ok", "pending", "unknown", "warning", "critical"]
    statuses = [status, *(other.overall for _, other in others)]

    return max(statuses, key=lambda item: order.index(item) if item in order else 0)


def _hostname() -> str:
    import socket

    return socket.gethostname()
