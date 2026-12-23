from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from aistack.access.exposure_files import load_wishes, read_snapshot

COLLECTED = datetime(2026, 12, 23, 9, 57, 34, tzinfo=timezone.utc)
GOOD = "# aistack-collected-at: 2026-12-23T09:57:34+00:00\nrules: 1\nrule: status-404 - -\n"


def test_read_snapshot_fresh(tmp_path: Path) -> None:
    path = tmp_path / "tunnel-ingress.txt"
    path.write_text(GOOD, encoding="utf-8")

    assert read_snapshot(path, COLLECTED + timedelta(minutes=5)) is not None


def test_read_snapshot_old_missing_or_broken_is_none(tmp_path: Path) -> None:
    path = tmp_path / "tunnel-ingress.txt"

    assert read_snapshot(path, COLLECTED) is None

    path.write_text(GOOD, encoding="utf-8")
    assert read_snapshot(path, COLLECTED + timedelta(hours=1)) is None

    path.write_text("rien", encoding="utf-8")
    assert read_snapshot(path, COLLECTED) is None

    path.write_bytes(b"\xff\xfe\x00")
    assert read_snapshot(path, COLLECTED) is None


def test_wishes_missing_or_empty_is_none(tmp_path: Path) -> None:
    path = tmp_path / "exposure_owner.yml"

    assert load_wishes(path).internet == frozenset()

    path.write_text("", encoding="utf-8")
    assert load_wishes(path).own_account == frozenset()


def test_wishes_read(tmp_path: Path) -> None:
    path = tmp_path / "exposure_owner.yml"
    path.write_text(
        "internet: [service:jellyfin, service:vault]\n"
        "own_account: [service:jellyfin, service:vault]\n"
        "admin_paths:\n  service:vault: [/admin]\n",
        encoding="utf-8",
    )

    wishes = load_wishes(path)

    assert wishes.wanted("service:vault")
    assert wishes.admin_paths == {"service:vault": ("/admin",)}


@pytest.mark.parametrize(
    "text",
    [
        "[1, 2]\n",
        "internet: service:a\n",
        "internet: [jellyfin]\n",
        "internet: [1]\n",
        "admin_paths: [a]\n",
        "admin_paths:\n  vault: [/admin]\n",
        "admin_paths:\n  service:vault: admin\n",
        "admin_paths:\n  service:vault: [admin]\n",
    ],
)
def test_wishes_wrong_shape_is_value_error(tmp_path: Path, text: str) -> None:
    path = tmp_path / "exposure_owner.yml"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError):
        load_wishes(path)
