"""
The health banner beside the console (`ADR-0038`, B5b): generated with it, in each language, for the advanced console.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aistack.cli import console_render as cli


@pytest.fixture
def workspace(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_the_console_render_leaves_the_banner_beside_the_console_in_each_language(workspace: Path):
    cli.main()

    generated = workspace / "reports" / "generated"
    french = (generated / "console-banner.html").read_text(encoding="utf-8")
    english = (generated / "console-banner.en.html").read_text(encoding="utf-8")

    assert french.startswith('<section class="health-cartouche"') and english.startswith('<section class="health-cartouche"')
    assert "État de santé du homelab" in french
    assert french != english
