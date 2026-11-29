"""`RuntimeFinding.evidence_text` — the channel that lets an AI Runtime
operation's prompt (`aistack.ai_runtime.operations`) read the specific
facts a finding's `evidence` carries, which `interpretation`/`remediation`
alone often do not name (e.g. which domain a weight is missing for)."""

from __future__ import annotations

from aistack.contracts.runtime_finding import CitedReading, MatchedLine, RuntimeFinding
from aistack.contracts.runtime_observation import LogEntry
from aistack.contracts.storage_reading import StorageReading


def _finding(evidence: tuple[MatchedLine | CitedReading, ...]) -> RuntimeFinding:
    return RuntimeFinding(
        subject="aistack.cli.console_render",
        signature="FDN-point7/self_monitoring",
        interpretation="aistack.cli.console_render ne produit plus de page depuis 2026-11-29T16:50:00+01:00",
        remediation="corrige ce qui empêche ce rendu de se terminer, puis relance-le",
        confidence="failing",
        grounding="le constat de la vigile sur ce rendu",
        evidence=evidence,
    )


def test_evidence_text_joins_the_matched_lines_in_order() -> None:
    finding = _finding(
        (
            MatchedLine(LogEntry(offset=0, text="Traceback (most recent call last):")),
            MatchedLine(
                LogEntry(
                    offset=1,
                    text="ValueError: OPS-0008 declares no weight for domain 'Services Linux'",
                )
            ),
        )
    )

    text = finding.evidence_text()

    assert text == (
        "Traceback (most recent call last):\n"
        "ValueError: OPS-0008 declares no weight for domain 'Services Linux'"
    )


def test_evidence_text_skips_a_matched_line_with_no_text() -> None:
    finding = _finding(
        (
            MatchedLine(LogEntry(offset=0, text="")),
            MatchedLine(LogEntry(offset=1, text="the real line")),
        )
    )

    assert finding.evidence_text() == "the real line"


def test_evidence_text_reads_a_cited_reading_as_a_plain_string() -> None:
    finding = _finding(
        (
            CitedReading(
                provider="aistack.provider.storage",
                reading=StorageReading(
                    mount="/", total_bytes=100, used_bytes=99, free_bytes=1
                ),
            ),
        )
    )

    text = finding.evidence_text()

    assert "StorageReading" in text and "/" in text


def test_evidence_text_is_capped_at_the_given_limit() -> None:
    finding = _finding(
        tuple(MatchedLine(LogEntry(offset=i, text=f"line {i}")) for i in range(5))
    )

    assert finding.evidence_text(limit=2).splitlines() == ["line 0", "line 1"]
