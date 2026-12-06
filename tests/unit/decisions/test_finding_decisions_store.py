import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aistack.decisions import decision as d
from aistack.decisions import store

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def test_a_missing_file_is_no_decision(tmp_path: Path) -> None:
    assert store.read(tmp_path) == {}


def test_a_decision_comes_back_as_written(tmp_path: Path) -> None:
    decision = d.accept("security:exposure.undeclared.8187", 1, "relais TV", "fabrice", NOW)

    store.record(tmp_path, decision)

    assert store.read(tmp_path) == {decision.ref: decision}


def test_a_new_decision_replaces_the_old_one_on_the_same_finding(tmp_path: Path) -> None:
    store.record(tmp_path, d.snooze("a", 1, 1, "f", NOW))
    later = d.snooze("a", 1, 30, "f", NOW + timedelta(hours=1))

    store.record(tmp_path, later)

    assert store.read(tmp_path) == {"a": later}


def test_unreadable_file_counts_as_no_decision(tmp_path: Path) -> None:
    (tmp_path / store.FILE).write_text("{not json", encoding="utf-8")

    assert store.read(tmp_path) == {}


def test_a_file_of_the_wrong_shape_counts_as_no_decision(tmp_path: Path) -> None:
    (tmp_path / store.FILE).write_text(json.dumps(["x"]), encoding="utf-8")

    assert store.read(tmp_path) == {}


def test_a_bad_entry_is_skipped_and_the_good_ones_kept(tmp_path: Path) -> None:
    good = d.snooze("a", 1, 7, "f", NOW)
    store.write(tmp_path, {"a": good})
    body = json.loads((tmp_path / store.FILE).read_text(encoding="utf-8"))
    body["decisions"] += [{"ref": "b", "kind": "nonsense"}, {"ref": "c", "kind": "snooze"}, "text", {"kind": "accept"}]
    (tmp_path / store.FILE).write_text(json.dumps(body), encoding="utf-8")

    assert store.read(tmp_path) == {"a": good}


def test_withdraw_shows_the_finding_again(tmp_path: Path) -> None:
    store.record(tmp_path, d.snooze("a", 1, 7, "f", NOW))

    assert store.withdraw(tmp_path, "a", "fabrice", NOW) is True
    assert store.read(tmp_path) == {}
    assert store.withdraw(tmp_path, "a", "fabrice", NOW) is False


def test_every_change_is_journaled(tmp_path: Path) -> None:
    store.record(tmp_path, d.accept("a", 1, "voulu", "fabrice", NOW))
    store.withdraw(tmp_path, "a", "fabrice", NOW + timedelta(days=1))

    lines = [json.loads(line) for line in (tmp_path / store.JOURNAL).read_text(encoding="utf-8").splitlines()]

    assert [line["action"] for line in lines] == ["decide", "withdraw"]
    assert lines[0]["ref"] == "a" and lines[0]["kind"] == "accept" and lines[0]["reason"] == "voulu"
    assert lines[1]["by"] == "fabrice"


def test_writing_leaves_no_temporary_file(tmp_path: Path) -> None:
    store.record(tmp_path, d.snooze("a", 1, 7, "f", NOW))

    assert sorted(path.name for path in tmp_path.iterdir()) == [store.FILE, store.JOURNAL]


def test_the_directory_is_created_when_missing(tmp_path: Path) -> None:
    directory = tmp_path / "reports" / "generated"

    store.record(directory, d.snooze("a", 1, 7, "f", NOW))

    assert (directory / store.FILE).is_file()
