"""The Exposition domain of the health cockpit (`ADR-0038` § 8, X5, 2026-12-23)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import aistack.health
from aistack.access.exposure_health import DOMAIN, exposure_domain
from aistack.contracts.exposure_gap import ExposureGap
from aistack.i18n import translator_for

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)

TARGETS = """\
targets:
  - name: Jellyfin
    url: https://jellyfin.example.org
  - name: Gitea
    url: https://gitea.example.org
  - name: Vaultwarden
    url: https://vault.example.org
  - name: Komga
    url: https://komga.example.org
"""


def _snapshot(directory: Path, *rules: str, at: datetime = NOW) -> Path:
    path = directory / "tunnel-ingress.txt"
    lines = [f"# aistack-collected-at: {at.isoformat()}", f"rules: {len(rules) + 1}"]
    lines += [f"rule: {rule}" for rule in rules]
    lines.append("rule: status-404 - -")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return path


def _files(directory: Path, wishes: str = "") -> tuple[Path, Path]:
    targets = directory / "cmdb_probe_targets.yml"
    targets.write_text(TARGETS, encoding="utf-8")
    owner = directory / "exposure_owner.yml"
    owner.write_text(wishes, encoding="utf-8")

    return targets, owner


def _domain(tmp_path: Path, wishes: str, *rules: str):
    targets, owner = _files(tmp_path, wishes)

    return exposure_domain(_snapshot(tmp_path, *rules), targets, owner, NOW)


def _subjects(domain) -> list[tuple[str, str]]:
    return [(finding.subject, finding.signature) for finding in domain.findings]


def test_what_is_as_wanted_is_not_a_finding(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:jellyfin']\nown_account: ['service:jellyfin']\n",
        "app jellyfin.example.org -",
        "status-403 gitea.example.org -",
    )

    assert domain.name == DOMAIN and domain.instrumented and domain.findings == ()


def test_a_new_container_is_private_by_construction(tmp_path: Path) -> None:
    """No rule names Komga and nobody asked for it: the catch-all answers, and there is nothing to report."""

    domain = _domain(tmp_path, "", "status-403 gitea.example.org -")

    assert domain.instrumented and domain.findings == ()


def test_a_service_on_the_internet_that_is_not_wanted_is_a_finding(
    tmp_path: Path,
) -> None:
    domain = _domain(tmp_path, "", "app gitea.example.org -")

    assert _subjects(domain) == [("Gitea", "ADR-0038/exposed")]
    (finding,) = domain.findings
    assert finding.qualifications == ("OPS-0004/deployment-misconfiguration",)
    assert "gitea.example.org" in finding.interpretation


def test_a_service_wanted_and_closed_is_a_finding(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:jellyfin']\nown_account: ['service:jellyfin']\n",
        "status-403 jellyfin.example.org -",
    )

    assert _subjects(domain) == [("Jellyfin", "ADR-0038/not-open")]


def test_a_service_asked_for_without_protection_is_a_finding(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path, "internet: ['service:komga']\n", "status-403 komga.example.org -"
    )

    assert _subjects(domain) == [("Komga", "ADR-0038/not-allowed")]


def test_both_gaps_of_one_service_are_two_findings_with_two_signatures(
    tmp_path: Path,
) -> None:
    domain = _domain(
        tmp_path, "internet: ['service:gitea']\n", "app gitea.example.org -"
    )

    assert sorted(_subjects(domain)) == [
        ("Gitea", "ADR-0038/exposed"),
        ("Gitea", "ADR-0038/not-allowed"),
    ]


def test_an_administration_path_that_answers_is_a_finding(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:vaultwarden']\nown_account: ['service:vaultwarden']\n"
        "admin_paths:\n  service:vaultwarden: ['/admin']\n",
        "app vault.example.org -",
    )

    (finding,) = domain.findings
    assert finding.signature == "ADR-0038/admin-open"
    assert "/admin" in finding.interpretation


def test_a_closed_administration_path_is_not_a_finding(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:vaultwarden']\nown_account: ['service:vaultwarden']\n"
        "admin_paths:\n  service:vaultwarden: ['/admin']\n",
        "status-403 vault.example.org /admin",
        "app vault.example.org -",
    )

    assert domain.findings == ()


def test_a_name_outside_the_catalogue_is_judged_only_once_classed(
    tmp_path: Path,
) -> None:
    open_name = ("app home.example.org -",)

    assert _domain(tmp_path, "", *open_name).findings == ()

    classed = _domain(
        tmp_path, "public_by_design: ['host:home.example.org']\n", *open_name
    )
    assert [finding.signature for finding in classed.findings] == ["ADR-0038/exposed"]


def test_no_snapshot_is_not_instrumented_and_names_the_path(tmp_path: Path) -> None:
    targets, owner = _files(tmp_path)
    domain = exposure_domain(tmp_path / "absent.txt", targets, owner, NOW)

    assert not domain.instrumented and "absent.txt" in domain.note


def test_an_old_snapshot_is_not_instrumented(tmp_path: Path) -> None:
    targets, owner = _files(tmp_path)
    path = _snapshot(tmp_path, "app gitea.example.org -", at=NOW - timedelta(hours=2))
    domain = exposure_domain(path, targets, owner, NOW)

    assert not domain.instrumented and "older than 30 minutes" in domain.note


def test_unreadable_wishes_are_not_instrumented(tmp_path: Path) -> None:
    targets, owner = _files(tmp_path, "internet: 3\n")
    domain = exposure_domain(
        _snapshot(tmp_path, "app gitea.example.org -"), targets, owner, NOW
    )

    assert not domain.instrumented and "wishes are not readable" in domain.note


def test_an_unreadable_list_of_services_is_not_instrumented(tmp_path: Path) -> None:
    _, owner = _files(tmp_path)
    domain = exposure_domain(
        _snapshot(tmp_path, "app gitea.example.org -"),
        tmp_path / "absent.yml",
        owner,
        NOW,
    )

    assert not domain.instrumented and "list of services" in domain.note


@pytest.mark.parametrize("language", ["en", "fr"])
def test_every_gap_has_its_catalog_entries(tmp_path: Path, language: str) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:gitea', 'service:komga']\nown_account: ['service:vaultwarden']\n"
        "admin_paths:\n  service:vaultwarden: ['/admin']\n",
        "app gitea.example.org -",
        "app vault.example.org -",
        "status-403 komga.example.org -",
    )
    t = translator_for(language)

    assert {finding.signature for finding in domain.findings} == {
        "ADR-0038/exposed",
        "ADR-0038/not-allowed",
        "ADR-0038/admin-open",
    }
    for finding in domain.findings:
        assert finding.message is not None
        for item in (*finding.message.interpretation, *finding.message.remediation):
            assert item.key in t.messages, (language, item.key)


def test_the_english_catalog_says_exactly_what_the_finding_says(tmp_path: Path) -> None:
    domain = _domain(
        tmp_path,
        "internet: ['service:gitea', 'service:komga', 'service:jellyfin']\nown_account: ['service:vaultwarden', 'service:jellyfin']\n"
        "admin_paths:\n  service:vaultwarden: ['/admin', '/api/admin']\n",
        "app gitea.example.org -",
        "app vault.example.org -",
        "status-403 jellyfin.example.org -",
    )
    t = translator_for("en")

    assert {finding.signature for finding in domain.findings} == {
        "ADR-0038/exposed",
        "ADR-0038/not-open",
        "ADR-0038/not-allowed",
        "ADR-0038/admin-open",
    }
    for finding in domain.findings:
        assert finding.message is not None
        said = " ".join(
            t(p.key, **dict(p.params)) for p in finding.message.interpretation
        )
        assert said == finding.interpretation
        done = " ".join(t(p.key, **dict(p.params)) for p in finding.message.remediation)
        assert done == finding.remediation


def test_the_domain_has_a_weight_of_twenty_five() -> None:
    from aistack.health.score_weights import health_score_weights

    shipped = (
        Path(aistack.health.__file__).parent
        / "definitions"
        / "health_score_weights.yml"
    )
    weights, note = health_score_weights(shipped)

    assert weights is not None, note
    assert weights.for_domain(DOMAIN) == 25


def test_the_contract_refuses_what_it_cannot_say() -> None:
    with pytest.raises(ValueError, match="names no service"):
        ExposureGap(
            service=" ", name="X", gap="exposed", measure="internet", protection="none"
        )

    with pytest.raises(ValueError, match="not an exposure gap"):
        ExposureGap(
            service="service:x",
            name="X",
            gap="open",
            measure="internet",
            protection="none",
        )

    with pytest.raises(ValueError, match="names no path"):
        ExposureGap(
            service="service:x",
            name="X",
            gap="admin-open",
            measure="internet",
            protection="own",
        )
