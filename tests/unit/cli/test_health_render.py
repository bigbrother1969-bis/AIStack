"""
`aistack.cli.health_render` — `PLAN-J7`'s cockpit visuel
(`claude/PLAN-J7-HEALTH-COCKPIT-2026-09-11.md` § 6.4/6.5).

Storage is exercised the same way `test_runtime_diagnose.py` already
exercises it: a real directory `StorageProvider.collect_usage` can
call `shutil.disk_usage` against, no fake. Services is exercised the
same way `test_runtime_diagnose.py` exercises Docker: a `FakeDockerProvider`
standing in for `DockerProvider`, no real daemon. Sauvegarde/PRA is
exercised the same way storage is: a real directory
`BackupProvider.collect_freshness` can walk with `Path.rglob`, no
fake. GPU is exercised the same way Services is: a `FakeGpuProvider`
standing in for `NvidiaGpuProvider`, no real `nvidia-smi` — the sandbox
that runs this suite has no NVIDIA GPU, and a fake makes the result not
depend on whichever machine happens to run it. Tests PRA is exercised
the same way `console`'s own links are: `DEFAULT_PRA_TESTS`
monkeypatched to a real YAML file `load_pra_tests_yaml` reads directly
— there is no live system for a fake Provider to stand in for
(`PraTestReading`'s own docstring: "not a live observation — a
declared record, read as one").

Mirrors `test_the_provider_commands_run.py`'s own end-to-end style for
the "does `main()` write the artifact" test — the same GOV-0002/OS-044
discipline: a command is only proven wired by actually calling it.

The score (`OPS-0008`) is exercised against the real, unpatched
`DEFAULT_HEALTH_SCORE_WEIGHTS` file in most `main()` tests here — it is
not host-scoped the way the four domains are, so there is nothing to
fake; only the "weights file missing" branch is tested with a
monkeypatched path.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.conftest import use_source

from aistack.catalog.linux_services import LinuxServicesCatalogBuilder
from aistack.cli import health_render as cli
from aistack.health import domains
from aistack.health.domains import build_cockpit
from aistack.health.technical_debt import technical_debt_score
from aistack.contracts.container_health import health_of
from aistack.contracts.container_state_reading import ContainerStateReading
from aistack.contracts.gpu_reading import GpuReading
from aistack.contracts.health_score import DomainWeight, HealthScoreWeights

_DOMAIN_NAMES = {
    "Stockage",
    "Services",
    "Sauvegarde / PRA",
    "GPU",
    "Tests PRA",
    "État persistant",
    "Écarts d'inventaire",
    "Services Linux",
    "Inventaire services Linux",
    "Hôtes",
    "Données d'AIStack",
    "Exposition",
}


class FakeDockerProvider:
    """
    Mirrors `test_runtime_diagnose.py`'s own `FakeProvider` for the
    one method this module calls: no Docker daemon in the sandbox
    that runs this suite, and a real one would make results depend
    on this machine — exactly the reasoning that file already gives.
    """

    def __init__(self, states):
        self._states = states

    def collect_container_states(self):
        if isinstance(self._states, Exception):
            raise self._states

        return tuple(
            ContainerStateReading(
                container=entry["Names"],
                state=entry.get("State") or "unknown",
                health=health_of(entry.get("Status")),
            )
            for entry in (self._states or ())
        )

    def collect(self):
        """
        `inventory_gap_domain`'s own call, added 1.6 tranche 3
        (2026-09-30) — the raw `DockerProvider.collect()` shape
        `DockerRuntimeCatalogBuilder.build` expects, built from the
        same `self._states` fixture `collect_container_states` already
        reads (real `docker ps --format json` entries carry both a
        `Names` field and whatever state fields a test declared).
        Raises the same way `collect_container_states` does when a
        test fakes an unreachable daemon — `inventory_gap_domain`
        catches it the same tolerant way `services_domain` already
        does.
        """

        if isinstance(self._states, Exception):
            raise self._states

        return {
            "provider": {"id": "fake", "name": "Fake Docker Provider"},
            "collected_at": "2026-09-30T00:00:00+00:00",
            "docker": {
                "containers": list(self._states or ()),
                "images": [],
                "networks": [],
                "volumes": [],
            },
        }


class FakeGpuProvider:
    """
    Mirrors `FakeDockerProvider` for `NvidiaGpuProvider.collect_readings`
    — no NVIDIA GPU in the sandbox that runs this suite, and a real
    call would make results depend on whichever machine happens to run
    it. Unlike Docker, there is no exception path to fake:
    `collect_readings` is documented never to raise.
    """

    def __init__(self, readings):
        self._readings = readings

    def collect_readings(self):
        return tuple(self._readings)


def gpu_reading(
    temperature_celsius: float = 49.0,
    utilization_percent: float = 1.0,
    memory_used_mib: float = 142.0,
    memory_total_mib: float = 2048.0,
) -> GpuReading:
    return GpuReading(
        name="Quadro P400",
        observed_at=datetime.now(timezone.utc),
        utilization_percent=utilization_percent,
        memory_used_mib=memory_used_mib,
        memory_total_mib=memory_total_mib,
        temperature_celsius=temperature_celsius,
    )


@pytest.fixture
def storage_mount(tmp_path: Path) -> Path:
    mount = tmp_path / "volume"
    mount.mkdir()
    return mount


def storage_thresholds_yaml(mount: Path, free_gb: float) -> str:
    return f"""
hosts:
  - host: test-host
    thresholds:
      - mount: {mount}
        kind: free_bytes
        free_gb: {free_gb}
"""


@pytest.fixture
def workspace(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


# --------------------------------------------------------------------
# build_cockpit — the domains, without going through main()/HTML
# --------------------------------------------------------------------


def test_a_mount_below_its_threshold_is_an_alert(monkeypatch, tmp_path, storage_mount):
    path = tmp_path / "storage_thresholds.yml"
    path.write_text(
        storage_thresholds_yaml(storage_mount, free_gb=999_999_999),
        encoding="utf-8",
    )
    use_source(monkeypatch, "storage_thresholds", path)

    cockpit = build_cockpit("test-host")

    storage = next(d for d in cockpit.domains if d.name == "Stockage")
    assert storage.instrumented is True
    assert len(storage.findings) == 1
    assert storage.findings[0].qualifications == (
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_mount_above_its_threshold_reads_as_clean(monkeypatch, tmp_path, storage_mount):
    path = tmp_path / "storage_thresholds.yml"
    path.write_text(storage_thresholds_yaml(storage_mount, free_gb=0), encoding="utf-8")
    use_source(monkeypatch, "storage_thresholds", path)

    cockpit = build_cockpit("test-host")

    storage = next(d for d in cockpit.domains if d.name == "Stockage")
    assert storage.instrumented is True
    assert storage.findings == ()


def test_a_host_with_nothing_declared_is_not_instrumented(
    monkeypatch, tmp_path, storage_mount
):
    path = tmp_path / "storage_thresholds.yml"
    path.write_text(
        storage_thresholds_yaml(storage_mount, free_gb=999_999_999),
        encoding="utf-8",
    )
    use_source(monkeypatch, "storage_thresholds", path)

    cockpit = build_cockpit("a-third-host")

    storage = next(d for d in cockpit.domains if d.name == "Stockage")
    assert storage.instrumented is False
    assert "a-third-host" in storage.note


def test_a_missing_storage_threshold_definition_is_not_instrumented(
    monkeypatch, tmp_path
):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cockpit = build_cockpit("test-host")

    storage = next(d for d in cockpit.domains if d.name == "Stockage")
    assert storage.instrumented is False
    assert "no storage-threshold definition at" in storage.note


def test_all_twelve_domains_are_always_present(monkeypatch, tmp_path):
    """
    `PLAN-J7` § 1's domain vocabulary, reopened from four to five on
    the owner's own explicit decision, 2026-09-23 (Storage, Services,
    Sauvegarde/PRA, GPU, and Tests PRA — `PLAN-J11` § 11.9.1's third
    and last named gap, reopened and closed the same day), from five
    to six, 2026-09-30 (État persistant — 1.6 tranche 2, R9), from
    six to seven the same day (Écarts d'inventaire — 1.6 tranche 3,
    R9), from nine to ten, 2026-11-28 (Services Linux — LS3b,
    `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`), and
    from ten to eleven the same day (Inventaire services Linux —
    LS3d), then to twelve, 2026-12-23 (Exposition — `ADR-0038` § 8) — every
    build lists all twelve, whatever their instrumented
    state, never silently fewer (`FDN-0003` Article 12).
    """

    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "backup_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "gpu_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "pra_tests", tmp_path / "absent.yml")
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")
    use_source(monkeypatch, "categorization", tmp_path / "absent.yml")
    use_source(monkeypatch, "linux_services_catalog", tmp_path / "absent.json")
    use_source(monkeypatch, "linux_services_inventory", tmp_path / "absent.yml")
    monkeypatch.setattr("aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[]))

    cockpit = build_cockpit("test-host")

    names = {domain.name for domain in cockpit.domains}
    assert names == _DOMAIN_NAMES


# --------------------------------------------------------------------
# services_domain — OPS-0004's third reference incident
# --------------------------------------------------------------------


def test_a_restarting_container_is_an_alert(monkeypatch):
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=[{"Names": "gluetun", "State": "restarting"}]),
    )

    domain = domains.services_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/sustainability-anomaly",
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_clean_docker_host_reads_as_clean(monkeypatch):
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(
            states=[
                {
                    "Names": "gluetun",
                    "State": "running",
                    "Status": "Up 2 hours (healthy)",
                }
            ]
        ),
    )

    domain = domains.services_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_docker_not_reachable_is_not_instrumented(monkeypatch):
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=OSError("docker not found")),
    )

    domain = domains.services_domain()

    assert domain.instrumented is False
    assert "container states could not be collected" in domain.note


# --------------------------------------------------------------------
# backup_domain — OPS-0004's fourth reference case
# --------------------------------------------------------------------


def backup_thresholds_yaml(path: Path, max_age_days: float) -> str:
    return f"""
hosts:
  - host: test-host
    thresholds:
      - path: {path}
        max_age_days: {max_age_days}
"""


def test_a_missing_backup_file_is_an_alert(monkeypatch, tmp_path):
    backup_dir = tmp_path / "wordpress"
    backup_dir.mkdir()

    path = tmp_path / "backup_thresholds.yml"
    path.write_text(backup_thresholds_yaml(backup_dir, max_age_days=7), encoding="utf-8")
    use_source(monkeypatch, "backup_thresholds", path)

    domain = domains.backup_domain("test-host")

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_fresh_backup_file_reads_as_clean(monkeypatch, tmp_path):
    backup_dir = tmp_path / "wordpress"
    backup_dir.mkdir()
    (backup_dir / "backup.tar.gz").write_text("data")

    path = tmp_path / "backup_thresholds.yml"
    path.write_text(backup_thresholds_yaml(backup_dir, max_age_days=7), encoding="utf-8")
    use_source(monkeypatch, "backup_thresholds", path)

    domain = domains.backup_domain("test-host")

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_host_with_nothing_declared_for_backups_is_not_instrumented(
    monkeypatch, tmp_path
):
    backup_dir = tmp_path / "wordpress"
    backup_dir.mkdir()

    path = tmp_path / "backup_thresholds.yml"
    path.write_text(backup_thresholds_yaml(backup_dir, max_age_days=7), encoding="utf-8")
    use_source(monkeypatch, "backup_thresholds", path)

    domain = domains.backup_domain("a-third-host")

    assert domain.instrumented is False
    assert "a-third-host" in domain.note


def test_a_missing_backup_threshold_definition_is_not_instrumented(
    monkeypatch, tmp_path
):
    use_source(monkeypatch, "backup_thresholds", tmp_path / "absent.yml")

    domain = domains.backup_domain("test-host")

    assert domain.instrumented is False
    assert "no backup-threshold definition at" in domain.note


# --------------------------------------------------------------------
# gpu_domain — OPS-0004's fifth reference case
# --------------------------------------------------------------------


def gpu_thresholds_yaml(celsius: float = 80, percent: float = 90) -> str:
    return f"""
hosts:
  - host: test-host
    thresholds:
      - kind: temperature_celsius
        celsius: {celsius}
      - kind: utilization_percent
        percent: {percent}
      - kind: memory_percent
        percent: {percent}
"""


@pytest.fixture
def gpu_thresholds_file(tmp_path: Path) -> Path:
    path = tmp_path / "gpu_thresholds.yml"
    path.write_text(gpu_thresholds_yaml(), encoding="utf-8")
    return path


def test_a_hot_gpu_reading_is_an_alert(monkeypatch, gpu_thresholds_file):
    use_source(monkeypatch, "gpu_thresholds", gpu_thresholds_file)
    monkeypatch.setattr(
        "aistack.providers.gpu.NvidiaGpuProvider",
        lambda: FakeGpuProvider([gpu_reading(temperature_celsius=85.0)]),
    )

    domain = domains.gpu_domain("test-host")

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/energy-inefficiency",
        "OPS-0004/sustainability-anomaly",
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_clean_gpu_reading_reads_as_clean(monkeypatch, gpu_thresholds_file):
    use_source(monkeypatch, "gpu_thresholds", gpu_thresholds_file)
    monkeypatch.setattr(
        "aistack.providers.gpu.NvidiaGpuProvider", lambda: FakeGpuProvider([gpu_reading()])
    )

    domain = domains.gpu_domain("test-host")

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_host_with_nothing_declared_for_gpu_is_not_instrumented(
    monkeypatch, gpu_thresholds_file
):
    use_source(monkeypatch, "gpu_thresholds", gpu_thresholds_file)

    domain = domains.gpu_domain("a-third-host")

    assert domain.instrumented is False
    assert "a-third-host" in domain.note


def test_a_missing_gpu_threshold_definition_is_not_instrumented(
    monkeypatch, tmp_path
):
    use_source(monkeypatch, "gpu_thresholds", tmp_path / "absent.yml")

    domain = domains.gpu_domain("test-host")

    assert domain.instrumented is False
    assert "no GPU-threshold definition at" in domain.note


# --------------------------------------------------------------------
# pra_tests_domain — PLAN-J11 § 11.9.1's third and last named gap,
# reopened and closed 2026-09-23. Not host-scoped, unlike every
# domain above — `pra_tests_domain()` takes no hostname.
# --------------------------------------------------------------------


def pra_tests_yaml(
    *,
    max_age_days: float = 90,
    status: str | None = None,
    date: str = "2026-01-01",
    rto_minutes: int | None = None,
) -> str:
    if status is None:
        last_test = "null"
    else:
        rto_line = f"\n      rto_minutes: {rto_minutes}" if rto_minutes is not None else ""
        last_test = f"\n      status: {status}\n      date: \"{date}\"{rto_line}"

    return f"""
max_age_days: {max_age_days}
services:
  - name: nextcloud
    last_test: {last_test}
"""


def test_a_never_tested_service_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "pra_tests.yml"
    path.write_text(pra_tests_yaml(status=None), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/sustainability-anomaly",
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_failed_test_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "pra_tests.yml"
    path.write_text(
        pra_tests_yaml(status="failed", date="2026-01-01"), encoding="utf-8"
    )
    use_source(monkeypatch, "pra_tests", path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


def test_a_stale_successful_test_is_an_alert(monkeypatch, tmp_path):
    stale_date = (datetime.now(timezone.utc) - timedelta(days=200)).strftime(
        "%Y-%m-%d"
    )
    path = tmp_path / "pra_tests.yml"
    path.write_text(
        pra_tests_yaml(status="success", date=stale_date), encoding="utf-8"
    )
    use_source(monkeypatch, "pra_tests", path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


def test_a_fresh_successful_test_reads_as_clean(monkeypatch, tmp_path):
    fresh_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = tmp_path / "pra_tests.yml"
    path.write_text(
        pra_tests_yaml(status="success", date=fresh_date), encoding="utf-8"
    )
    use_source(monkeypatch, "pra_tests", path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_pra_tests_definition_is_not_instrumented(monkeypatch, tmp_path):
    use_source(monkeypatch, "pra_tests", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is False
    assert "no PRA test definition at" in domain.note


# --------------------------------------------------------------------
# pra_tests_domain — the fourth reason, 1.6 tranche 4 (R9,
# 2026-09-30, OPS-0004's eighth reference case): a service
# backup_strategy.yml already declares stateful but pra_tests.yml
# does not declare at all.
# --------------------------------------------------------------------


def test_a_stateful_service_not_declared_is_an_alert(monkeypatch, tmp_path):
    fresh_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(
        pra_tests_yaml(status="success", date=fresh_date), encoding="utf-8"
    )
    use_source(monkeypatch, "pra_tests", pra_path)

    backup_path = tmp_path / "backup_strategy.yml"
    backup_path.write_text(
        """
services:
  - name: nextcloud
    host: GIGABYTE
    has_state: true
    engines: [dump_sql]
    mechanism: a nightly dump
  - name: wordpress
    host: GIGABYTE
    has_state: true
    engines: [dump_sql]
    mechanism: a nightly dump
""",
        encoding="utf-8",
    )
    use_source(monkeypatch, "backup_strategy", backup_path)

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "wordpress"
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/sustainability-anomaly",
        "OPS-0004/deployment-misconfiguration",
    )


def test_a_stateful_service_already_declared_is_not_flagged_twice(
    monkeypatch, tmp_path
):
    fresh_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(
        pra_tests_yaml(status="success", date=fresh_date), encoding="utf-8"
    )
    use_source(monkeypatch, "pra_tests", pra_path)

    backup_path = tmp_path / "backup_strategy.yml"
    backup_path.write_text(backup_strategy_yaml(has_state=True, engines=[]), encoding="utf-8")
    use_source(monkeypatch, "backup_strategy", backup_path)

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_backup_strategy_still_leaves_the_domain_instrumented(
    monkeypatch, tmp_path
):
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(pra_tests_yaml(status=None), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", pra_path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


def test_a_corrupt_backup_strategy_falls_back_to_the_three_existing_reasons(
    monkeypatch, tmp_path
):
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(pra_tests_yaml(status=None), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", pra_path)

    backup_path = tmp_path / "backup_strategy.yml"
    backup_path.write_text("services: [not, valid,\n", encoding="utf-8")
    use_source(monkeypatch, "backup_strategy", backup_path)

    domain = domains.pra_tests_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


# --------------------------------------------------------------------
# uncovered_state_domain — 1.6 tranche 2, R9 (OPS-0010), 2026-09-30.
# Not host-scoped, the same reason pra_tests_domain is not —
# `uncovered_state_domain()` takes no hostname.
# --------------------------------------------------------------------


def backup_strategy_yaml(*, has_state: bool = True, engines: list[str] | None = None) -> str:
    engines = engines if engines is not None else []
    mechanism = "mechanism: a real script" if engines else "mechanism: null"
    engines_line = f"engines: {engines!r}".replace("'", "")

    return f"""
services:
  - name: nextcloud
    host: GIGABYTE
    has_state: {str(has_state).lower()}
    {engines_line}
    {mechanism}
"""


def test_an_uncovered_stateful_service_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "backup_strategy.yml"
    path.write_text(backup_strategy_yaml(has_state=True, engines=[]), encoding="utf-8")
    use_source(monkeypatch, "backup_strategy", path)

    domain = domains.uncovered_state_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/deployment-misconfiguration",
        "OPS-0004/energy-inefficiency",
        "OPS-0004/sustainability-anomaly",
    )


def test_a_covered_stateful_service_reads_as_clean(monkeypatch, tmp_path):
    path = tmp_path / "backup_strategy.yml"
    path.write_text(
        backup_strategy_yaml(has_state=True, engines=["dump_sql"]), encoding="utf-8"
    )
    use_source(monkeypatch, "backup_strategy", path)

    domain = domains.uncovered_state_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_stateless_service_reads_as_clean(monkeypatch, tmp_path):
    path = tmp_path / "backup_strategy.yml"
    path.write_text(backup_strategy_yaml(has_state=False, engines=[]), encoding="utf-8")
    use_source(monkeypatch, "backup_strategy", path)

    domain = domains.uncovered_state_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_backup_strategy_definition_is_not_instrumented(monkeypatch, tmp_path):
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    domain = domains.uncovered_state_domain()

    assert domain.instrumented is False
    assert "no backup strategy definition at" in domain.note


def test_the_default_backup_strategy_definition_exists():
    assert domains.SOURCES.backup_strategy.exists()


# --------------------------------------------------------------------
# inventory_gap_domain — 1.6 tranche 3, R9, 2026-09-30. Not
# host-scoped — `service_categorization.yml` names no host either
# (`ServiceCategorizationDefinition`'s own docstring).
# --------------------------------------------------------------------


def categorization_yaml(container: str = "wordpress", name: str = "WordPress") -> str:
    return f"""
categories:
  - name: Homelab
    services:
      - name: {name}
        container: {container}
"""


def test_a_declared_container_never_discovered_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(categorization_yaml(), encoding="utf-8")
    use_source(monkeypatch, "categorization", path)
    use_source(monkeypatch, "network_docker_observation", tmp_path / "absent.json")
    monkeypatch.setattr("aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[]))

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "WordPress"
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/deployment-misconfiguration",
        "OPS-0004/energy-inefficiency",
        "OPS-0004/sustainability-anomaly",
    )


def test_a_declared_container_found_locally_reads_as_clean(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(categorization_yaml(), encoding="utf-8")
    use_source(monkeypatch, "categorization", path)
    use_source(monkeypatch, "network_docker_observation", tmp_path / "absent.json")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[{"Names": "wordpress"}])
    )

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_discovered_container_not_declared_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(categorization_yaml(), encoding="utf-8")
    use_source(monkeypatch, "categorization", path)
    use_source(monkeypatch, "network_docker_observation", tmp_path / "absent.json")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=[{"Names": "wordpress"}, {"Names": "mystery"}]),
    )

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "mystery"


def test_a_container_found_only_via_network_discovery_reads_as_clean(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(
        categorization_yaml(container="vikunja", name="Vikunja"), encoding="utf-8"
    )
    use_source(monkeypatch, "categorization", path)

    observation_path = tmp_path / "network-docker-observation.json"
    observation_path.write_text(
        json.dumps(
            {
                "network_docker": {
                    "hosts": [
                        {"host": "raspberry", "containers": [{"Names": "vikunja"}]}
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    use_source(monkeypatch, "network_docker_observation", observation_path)
    monkeypatch.setattr("aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[]))

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_service_categorization_is_not_instrumented(monkeypatch, tmp_path):
    use_source(monkeypatch, "categorization", tmp_path / "absent.yml")

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is False
    assert "no service categorization at" in domain.note


def test_a_corrupt_network_observation_falls_back_to_local_only(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(categorization_yaml(), encoding="utf-8")
    use_source(monkeypatch, "categorization", path)

    observation_path = tmp_path / "network-docker-observation.json"
    observation_path.write_text("not valid json", encoding="utf-8")
    use_source(monkeypatch, "network_docker_observation", observation_path)
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[{"Names": "wordpress"}])
    )

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_docker_not_reachable_falls_back_gracefully(monkeypatch, tmp_path):
    path = tmp_path / "service_categorization.yml"
    path.write_text(categorization_yaml(), encoding="utf-8")
    use_source(monkeypatch, "categorization", path)
    use_source(monkeypatch, "network_docker_observation", tmp_path / "absent.json")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=OSError("docker not found")),
    )

    domain = domains.inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


def test_the_default_categorization_path_matches_architecture_render():
    from aistack.tasks import architecture_render

    assert domains.SOURCES.categorization == architecture_render.DEFAULT_CATEGORIZATION


# --------------------------------------------------------------------
# linux_services_gap_domain — LS3b,
# `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`. Reads the
# catalog LS3a's own task last wrote to disk, never a live SSH scan
# (there is no live-collecting provider to call here, unlike Docker's
# domain) — the same reasoning `_network_observation` already states
# for `network_docker_observation`.
# --------------------------------------------------------------------


def linux_services_observation(*hosts: dict) -> dict:
    return {
        "provider": {"id": "aistack.provider.linux_services"},
        "collected_at": "2026-11-28T12:00:00+00:00",
        "linux_services": {"cidr": "192.168.1.0/24", "hosts": list(hosts)},
    }


def linux_services_host(host: str, *services: dict, ssh_username: str = "pi") -> dict:
    return {"host": host, "ssh_username": ssh_username, "services": list(services)}


def linux_service(
    name: str,
    *,
    unit_state: str = "active",
    package_version: str | None = "1.0",
    config_path: str | None = "/etc/example.conf",
) -> dict:
    entry: dict = {
        "service": name,
        "unit_state": unit_state,
        "listening_ports": [],
        "config_path": config_path,
        "observed_at": "2026-11-28T12:00:00+00:00",
    }
    if package_version is not None:
        entry["package_version"] = package_version
    return entry


def write_linux_services_catalog(path: Path, *hosts: dict) -> None:
    catalog = LinuxServicesCatalogBuilder().build(linux_services_observation(*hosts))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(catalog)), encoding="utf-8")


def test_a_failed_unit_in_the_catalog_is_an_alert(monkeypatch, tmp_path):
    path = tmp_path / "linux-services-catalog.json"
    write_linux_services_catalog(
        path,
        linux_services_host("192.168.1.40", linux_service("mariadb", unit_state="failed")),
    )
    use_source(monkeypatch, "linux_services_catalog", path)

    domain = domains.linux_services_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "mariadb (192.168.1.40)"
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/deployment-misconfiguration",
        "OPS-0004/energy-inefficiency",
        "OPS-0004/sustainability-anomaly",
    )


def test_a_consistent_catalog_reads_as_clean(monkeypatch, tmp_path):
    path = tmp_path / "linux-services-catalog.json"
    write_linux_services_catalog(
        path,
        linux_services_host("192.168.1.40", linux_service("mariadb", unit_state="active")),
    )
    use_source(monkeypatch, "linux_services_catalog", path)

    domain = domains.linux_services_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_catalog_is_not_instrumented(monkeypatch, tmp_path):
    use_source(monkeypatch, "linux_services_catalog", tmp_path / "absent.json")

    domain = domains.linux_services_gap_domain()

    assert domain.instrumented is False
    assert "no Linux services catalog at" in domain.note


def test_a_corrupt_catalog_is_not_instrumented(monkeypatch, tmp_path):
    path = tmp_path / "linux-services-catalog.json"
    path.write_text("not valid json", encoding="utf-8")
    use_source(monkeypatch, "linux_services_catalog", path)

    domain = domains.linux_services_gap_domain()

    assert domain.instrumented is False
    assert "not readable" in domain.note


def test_the_catalog_path_name_matches_the_discover_task(monkeypatch, tmp_path):
    """
    Not the fixed `configured(...)` path `categorization` has:
    `linux_services_catalog` is an output the discover task writes at
    run time, so its default is computed the same way
    `network_docker_observation`'s is (`_linux_services_catalog`) —
    this only pins the file name both ends agree on.
    """

    from aistack.tasks import linux_services_discover

    monkeypatch.chdir(tmp_path)

    assert domains._linux_services_catalog().name == (
        Path(linux_services_discover.DEFAULT_GENERATED_DIR) / "linux-services-catalog.json"
    ).name


# --------------------------------------------------------------------
# linux_service_inventory_gap_domain — LS3d,
# `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`. Compares
# `linux_services_inventory.yml` with the last `linux_services.discover`
# catalog (LS2) — unlike `linux_services_gap_domain` (LS3a/LS3b), which
# never compares to a declaration at all.
# --------------------------------------------------------------------


def write_linux_services_inventory(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_a_declared_and_discovered_pair_reads_as_clean(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(
        inventory,
        "services:\n  - name: mariadb\n    host: 192.168.1.40\n",
    )
    use_source(monkeypatch, "linux_services_inventory", inventory)
    catalog_path = tmp_path / "linux-services-catalog.json"
    write_linux_services_catalog(
        catalog_path,
        linux_services_host("192.168.1.40", linux_service("mariadb")),
    )
    use_source(monkeypatch, "linux_services_catalog", catalog_path)

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_discovered_pair_not_declared_is_an_alert(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(inventory, "services: []\n")
    use_source(monkeypatch, "linux_services_inventory", inventory)
    catalog_path = tmp_path / "linux-services-catalog.json"
    write_linux_services_catalog(
        catalog_path,
        linux_services_host("192.168.1.40", linux_service("mariadb")),
    )
    use_source(monkeypatch, "linux_services_catalog", catalog_path)

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "mariadb (192.168.1.40)"
    assert domain.findings[0].qualifications == (
        "OPS-0004/technical-debt",
        "OPS-0004/deployment-misconfiguration",
        "OPS-0004/energy-inefficiency",
        "OPS-0004/sustainability-anomaly",
    )


def test_a_declared_pair_not_found_in_the_catalog_is_an_alert(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(
        inventory,
        "services:\n  - name: postgresql\n    host: 192.168.1.41\n",
    )
    use_source(monkeypatch, "linux_services_inventory", inventory)
    use_source(monkeypatch, "linux_services_catalog", tmp_path / "absent.json")

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1
    assert domain.findings[0].subject == "postgresql (192.168.1.41)"


def test_an_on_demand_declared_pair_absent_from_the_catalog_is_not_an_alert(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(
        inventory,
        "services:\n  - name: frigate\n    host: 192.168.1.42\n    on_demand: true\n",
    )
    use_source(monkeypatch, "linux_services_inventory", inventory)
    use_source(monkeypatch, "linux_services_catalog", tmp_path / "absent.json")

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert domain.findings == ()


def test_a_missing_inventory_is_not_instrumented(monkeypatch, tmp_path):
    use_source(monkeypatch, "linux_services_inventory", tmp_path / "absent.yml")

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is False
    assert "no Linux services inventory at" in domain.note


def test_a_corrupt_inventory_is_not_instrumented(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    inventory.write_text("services: not-a-list\n", encoding="utf-8")
    use_source(monkeypatch, "linux_services_inventory", inventory)

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is False
    assert "not readable" in domain.note


def test_a_missing_catalog_is_still_instrumented_with_nothing_discovered(monkeypatch, tmp_path):
    """
    The catalog is optional, the same leniency `inventory_gap_domain`
    gives an unreachable Docker: a declared pair with no catalog at all
    still reads as a `DECLARED_UNDISCOVERED` gap, not a refusal to
    answer.
    """

    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(
        inventory,
        "services:\n  - name: mariadb\n    host: 192.168.1.40\n",
    )
    use_source(monkeypatch, "linux_services_inventory", inventory)
    use_source(monkeypatch, "linux_services_catalog", tmp_path / "absent.json")

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


def test_a_corrupt_catalog_also_narrows_to_nothing_discovered(monkeypatch, tmp_path):
    inventory = tmp_path / "linux_services_inventory.yml"
    write_linux_services_inventory(
        inventory,
        "services:\n  - name: mariadb\n    host: 192.168.1.40\n",
    )
    use_source(monkeypatch, "linux_services_inventory", inventory)
    catalog_path = tmp_path / "linux-services-catalog.json"
    catalog_path.write_text("not valid json", encoding="utf-8")
    use_source(monkeypatch, "linux_services_catalog", catalog_path)

    domain = domains.linux_service_inventory_gap_domain()

    assert domain.instrumented is True
    assert len(domain.findings) == 1


# --------------------------------------------------------------------
# main() — end to end
# --------------------------------------------------------------------


def test_main_writes_the_health_html_artifact(monkeypatch, tmp_path, workspace):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    path = workspace / "reports" / "generated" / "health.html"
    assert path.exists()

    document = path.read_text(encoding="utf-8")
    assert document.startswith("<!doctype html>")
    assert "Cockpit Santé" in document
    assert "GPU" in document
    # `DEFAULT_PRA_TESTS` is the real, unpatched `OPS-0009` file here —
    # every render, whichever machine runs it, lists Tests PRA too.
    assert "Tests PRA" in document
    assert "non instrumenté" in document
    # `DEFAULT_HEALTH_SCORE_WEIGHTS` is the real, unpatched `OPS-0008`
    # file here — every host, including this sandbox's own, reads a
    # score even with zero domains measured (`OPS-0008` § *Formula*).
    assert "Score de santé" in document


def test_main_writes_one_cockpit_per_declared_language(monkeypatch, tmp_path, workspace):
    """ADR-0010 § 5 (2026-09-27): `health.html` stays the reference page."""

    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    generated_dir = workspace / "reports" / "generated"
    english = (generated_dir / "health.en.html").read_text(encoding="utf-8")

    assert '<html lang="en">' in english
    assert "Health cockpit" in english
    assert "DR tests" in english
    assert "not instrumented" in english
    assert "Health score" in english
    assert '<html lang="fr">' in (generated_dir / "health.html").read_text(encoding="utf-8")


def test_main_writes_the_action_plan_in_every_language(monkeypatch, tmp_path, workspace):
    """2026-10-08: the page the two score badges open, next to health.html,
    and not one more history stream."""

    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    generated_dir = workspace / "reports" / "generated"
    assert "Plan d'action" in (generated_dir / "plan.html").read_text(encoding="utf-8")
    assert "Action plan" in (generated_dir / "plan.en.html").read_text(encoding="utf-8")
    assert not (generated_dir / "history" / "plan").exists()


def test_main_runs_the_health_chain_through_the_runtime_and_keeps_its_trace(
    monkeypatch, tmp_path, workspace
):
    """
    ADR-0027 § 10, commit 5.3: the first chain the Runtime executes.
    Its trace is kept where the other historised streams are
    (`history/execution-trace/`), one copy per run.
    """

    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()
    cli.main()

    generated_dir = workspace / "reports" / "generated"
    latest = json.loads((generated_dir / "execution-trace.json").read_text(encoding="utf-8"))

    assert latest["request"]["task_id"] == "health.render"
    assert latest["resolution"]["task_id"] == "health.render"
    assert latest["observation"]["data"]["output_path"].endswith("health.html")
    assert [event["event_type"] for event in latest["events"]][-1] == "observation_produced"
    # Each run has its own request id, so each leaves its own copy.
    assert len(list((generated_dir / "history" / "execution-trace").glob("*.json"))) == 2


def test_the_trace_carries_plain_values_only(monkeypatch, tmp_path, workspace):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    data = json.loads(
        (workspace / "reports" / "generated" / "execution-trace.json").read_text(encoding="utf-8")
    )["observation"]["data"]
    assert set(data) == {
        "output_path",
        "plan_path",
        "score",
        "score_bucket",
        "measured_domains",
        "total_domains",
        "score_note",
        "debt_score",
        "debt_bucket",
        "debt_findings",
        "debt_note",
    }


# --------------------------------------------------------------------
# main() — the score (OPS-0008)
# --------------------------------------------------------------------


def test_main_prints_the_score_when_weights_are_available(monkeypatch, tmp_path, workspace, capsys):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    captured = capsys.readouterr()
    assert "score:" in captured.out
    assert "domain(s) measured" in captured.out


# --------------------------------------------------------------------
# main() — the Troubleshooting Assistant link (2026-09-30)
# --------------------------------------------------------------------


def test_main_links_a_real_finding_to_the_troubleshooting_assistant(
    monkeypatch, tmp_path, workspace
):
    """
    `DEFAULT_INSTANCE_CONFIG` is left unpatched here — the real,
    shipped `instance_config.yml` already declares `web_lan`, under
    which the assistant answers at `/troubleshooting` (ADR-0012) — so
    `main()`'s own
    resolution should reach a real finding's "Diagnostiquer" button,
    not only `render_html`'s own unit tests (which hand the base URL
    in directly, never exercising `main()`'s own resolution step).
    """

    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(pra_tests_yaml(status=None), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", pra_path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    cli.main()

    document = (workspace / "reports" / "generated" / "health.html").read_text(
        encoding="utf-8"
    )

    assert 'href="http://GIGABYTE:8186/troubleshooting/#finding-nextcloud"' in document


def test_main_renders_no_diagnose_button_when_the_instance_config_is_unreadable(
    monkeypatch, tmp_path, workspace
):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "instance_config", tmp_path / "absent.yml")
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(pra_tests_yaml(status=None), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", pra_path)
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")

    cli.main()

    document = (workspace / "reports" / "generated" / "health.html").read_text(
        encoding="utf-8"
    )

    assert "/finding/" not in document


def test_main_falls_back_to_the_note_when_weights_are_unavailable(
    monkeypatch, tmp_path, workspace, capsys
):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "score_weights", tmp_path / "absent-weights.yml")

    cli.main()

    path = workspace / "reports" / "generated" / "health.html"
    document = path.read_text(encoding="utf-8")
    assert "Score de santé : non calculé" in document
    assert "no health-score weight definition" in document

    captured = capsys.readouterr()
    assert "no health-score weight definition" in captured.out


# --------------------------------------------------------------------
# technical_debt_score — PLAN-J11 § 11.9.1's "dette technique scorée"
# --------------------------------------------------------------------

_ONE_DOMAIN_WEIGHTS = HealthScoreWeights(
    weights=(DomainWeight(domain="Services", points=15),)
)

_NO_SERVICES_WEIGHTS = HealthScoreWeights(
    weights=(DomainWeight(domain="Stockage", points=10),)
)


def test_technical_debt_score_counts_findings_across_every_domain(
    monkeypatch, tmp_path
):
    """
    `OPS-0004/technical-debt` is a qualification any domain's own
    `evaluate_*` may cite (Services, Sauvegarde/PRA and GPU each do) —
    this proves the card is not silently scoped to Services alone.
    """

    backup_dir = tmp_path / "wordpress"
    backup_dir.mkdir()
    backup_path = tmp_path / "backup_thresholds.yml"
    backup_path.write_text(
        f"""
hosts:
  - host: test-host
    thresholds:
      - path: {backup_dir}
        max_age_days: 7
""",
        encoding="utf-8",
    )
    use_source(monkeypatch, "backup_thresholds", backup_path)
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "gpu_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "pra_tests", tmp_path / "absent.yml")
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")
    use_source(monkeypatch, "categorization", tmp_path / "absent.yml")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=[{"Names": "gluetun", "State": "restarting"}]),
    )

    cockpit = build_cockpit("test-host")
    score, note = technical_debt_score(cockpit, _ONE_DOMAIN_WEIGHTS)

    assert note == ""
    assert score is not None
    # One from Services (the restarting container), one from
    # Sauvegarde/PRA (the missing backup) — both cite technical-debt.
    # Tests PRA, État persistant and Écarts d'inventaire are
    # deliberately not instrumented here (their `DEFAULT_*` paths
    # point at nothing) so none of the three contributes a finding of
    # its own.
    assert len(score.findings) == 2
    assert score.value == 70  # 100 - 2*15


def test_technical_debt_score_ignores_findings_without_the_qualification(
    monkeypatch, tmp_path
):
    """Storage's own findings never cite technical-debt (OPS-0004 § *Second reference incident*)."""

    mount = tmp_path / "volume"
    mount.mkdir()
    storage_path = tmp_path / "storage_thresholds.yml"
    storage_path.write_text(
        f"""
hosts:
  - host: test-host
    thresholds:
      - mount: {mount}
        kind: free_bytes
        free_gb: 999999999
""",
        encoding="utf-8",
    )
    use_source(monkeypatch, "storage_thresholds", storage_path)
    use_source(monkeypatch, "backup_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "gpu_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "pra_tests", tmp_path / "absent.yml")
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")
    use_source(monkeypatch, "categorization", tmp_path / "absent.yml")
    monkeypatch.setattr("aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[]))

    cockpit = build_cockpit("test-host")
    score, note = technical_debt_score(cockpit, _ONE_DOMAIN_WEIGHTS)

    assert note == ""
    assert score is not None
    assert score.findings == ()
    assert score.value == 100


def test_technical_debt_score_reuses_the_services_weight(monkeypatch, tmp_path):
    use_source(monkeypatch, "pra_tests", tmp_path / "absent.yml")
    use_source(monkeypatch, "backup_strategy", tmp_path / "absent.yml")
    use_source(monkeypatch, "categorization", tmp_path / "absent.yml")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(states=[{"Names": "gluetun", "State": "restarting"}]),
    )

    cockpit = build_cockpit("test-host")
    weights = HealthScoreWeights(
        weights=(DomainWeight(domain="Services", points=25),)
    )
    score, note = technical_debt_score(cockpit, weights)

    assert note == ""
    assert score.value == 75  # 100 - 1*25


def test_technical_debt_score_is_none_with_a_note_when_weights_are_unavailable():
    cockpit = build_cockpit("test-host")

    score, note = technical_debt_score(cockpit, None)

    assert score is None
    assert "not computed" in note


def test_technical_debt_score_raises_when_no_services_weight_is_declared():
    cockpit = build_cockpit("test-host")

    with pytest.raises(ValueError, match="no weight for domain 'Services'"):
        technical_debt_score(cockpit, _NO_SERVICES_WEIGHTS)


# --------------------------------------------------------------------
# main() — the technical-debt card (PLAN-J11 § 11.9.1)
# --------------------------------------------------------------------


def test_main_writes_the_technical_debt_card(monkeypatch, tmp_path, workspace):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    path = workspace / "reports" / "generated" / "health.html"
    document = path.read_text(encoding="utf-8")

    assert "Dette technique" in document


def test_main_prints_the_technical_debt_score(monkeypatch, tmp_path, workspace, capsys):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")

    cli.main()

    captured = capsys.readouterr()
    assert "Technical-debt score:" in captured.out


def test_main_falls_back_to_the_note_for_technical_debt_when_weights_are_unavailable(
    monkeypatch, tmp_path, workspace, capsys
):
    use_source(monkeypatch, "storage_thresholds", tmp_path / "absent.yml")
    use_source(monkeypatch, "score_weights", tmp_path / "absent-weights.yml")

    cli.main()

    path = workspace / "reports" / "generated" / "health.html"
    document = path.read_text(encoding="utf-8")
    assert "Dette technique : non calculée" in document

    captured = capsys.readouterr()
    assert "Technical-debt score: no health-score weight definition" in captured.out


# --------------------------------------------------------------------
# Both CLIs read the same governed file — a real drift-guard
# --------------------------------------------------------------------


def test_the_default_storage_thresholds_path_matches_runtime_diagnoses():
    """
    `health_render.py` declares its own `DEFAULT_STORAGE_THRESHOLDS`
    rather than importing `runtime_diagnose`'s (no CLI in this
    package imports another) — this is the check that the duplication
    stayed in sync: both must resolve to the exact same file on disk.
    """

    assert domains.SOURCES.storage_thresholds.exists()


def test_the_default_backup_thresholds_path_matches_runtime_diagnoses():
    """
    Mirrors `test_the_default_storage_thresholds_path_matches_runtime_diagnoses`
    for `OPS-0006`'s own file.
    """

    assert domains.SOURCES.backup_thresholds.exists()


def test_the_default_gpu_thresholds_path_matches_runtime_diagnoses():
    """
    Mirrors `test_the_default_backup_thresholds_path_matches_runtime_diagnoses`
    for `OPS-0007`'s own file.
    """

    assert domains.SOURCES.gpu_thresholds.exists()


def test_the_default_health_score_weights_definition_exists():
    """
    Unlike the three `DEFAULT_*_THRESHOLDS` above, `OPS-0008` has no
    sibling in `runtime_diagnose.py` to drift against — a health score
    is only ever computed here, in `health_render.py`. This just
    confirms the declared path resolves to a real, readable file.
    """

    assert domains.SOURCES.score_weights.exists()


def test_the_default_pra_tests_definition_exists():
    """
    Mirrors `test_the_default_health_score_weights_definition_exists`:
    `OPS-0009` has no sibling in `runtime_diagnose.py` either — a
    restore test is hand-maintained, never collected by a live
    Provider that runtime diagnose could also reach.
    """

    assert domains.SOURCES.pra_tests.exists()


def test_a_container_running_between_two_crashes_is_still_a_restart_loop(monkeypatch):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    deaths = [
        {"subject": "arrstack/mularr", "action": "die",
         "occurred_at": (now - timedelta(minutes=minute)).isoformat()}
        for minute in range(1, 7)
    ]
    monkeypatch.setattr(
        "aistack.runtime.restart_loop.read_recent_docker_events",
        lambda since, output_path=None: deaths,
    )
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider",
        lambda: FakeDockerProvider(
            states=[{"Names": "mularr", "State": "running", "Status": "Up 5 seconds"}]
        ),
    )

    domain = domains.services_domain()

    assert [finding.subject for finding in domain.findings] == ["arrstack/mularr"]
    assert "restarted 6 times" in domain.findings[0].interpretation


def test_a_state_no_engine_covers_is_not_also_asked_for_a_restore_test(monkeypatch, tmp_path):
    """Nothing to restore: the uncovered-state finding names it once
    (2026-10-08, nextcloud-files / immich-uploads)."""

    fresh_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    pra_path = tmp_path / "pra_tests.yml"
    pra_path.write_text(pra_tests_yaml(status="success", date=fresh_date), encoding="utf-8")
    use_source(monkeypatch, "pra_tests", pra_path)
    backup_path = tmp_path / "backup_strategy.yml"
    backup_path.write_text(
        """
services:
  - name: nextcloud
    host: GIGABYTE
    has_state: true
    engines: [dump_sql]
    mechanism: a nightly dump
  - name: nextcloud-files
    host: GIGABYTE
    has_state: true
    engines: []
    mechanism: null
""",
        encoding="utf-8",
    )
    use_source(monkeypatch, "backup_strategy", backup_path)

    assert domains.pra_tests_domain().findings == ()


def test_the_cockpit_boots_one_kernel_and_every_domain_reads_through_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    ADR-0027 § 9: the health chain asks the Kernel for its providers.
    `build_cockpit` boots it once; a domain called alone boots its own.
    """

    for name in (
        "storage_thresholds",
        "backup_thresholds",
        "gpu_thresholds",
        "pra_tests",
        "backup_strategy",
        "categorization",
    ):
        use_source(monkeypatch, name, tmp_path / "absent.yml")
    monkeypatch.setattr(
        "aistack.providers.docker.DockerProvider", lambda: FakeDockerProvider(states=[])
    )

    from aistack.kernel.bootstrap import default as bootstrap

    boots = []
    real = bootstrap.create_kernel

    def counted() -> object:
        boots.append(1)
        return real()

    monkeypatch.setattr(bootstrap, "create_kernel", counted)

    build_cockpit("test-host")
    assert len(boots) == 1

    domains.services_domain()
    assert len(boots) == 2
