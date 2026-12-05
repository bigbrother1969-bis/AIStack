"""D1: the vigil tells Gotify at once when a data disk crosses a level (ADR-0032)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.load import load_boot_checks_yaml
from aistack.boot_checks.usage import Sample
from aistack.vigil import disk_notify as disks
from aistack.vigil.notify import State, read_state, write_state

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
VIDEO = "/media/Video"
TOTAL = 1833.59


def t(key: str, **values: object) -> str:
    return key.rsplit(".", 1)[-1] + ":" + ",".join(f"{name}={value}" for name, value in sorted(values.items()))


def disk(used: float, total: float = TOTAL, point: str = VIDEO) -> Sample:
    return Sample(NOW, point, total, used)


def run(
    *samples: Sample,
    levels: dict[str, str] | None = None,
    recent: dict | None = None,
    known: bool = True,
    definition: BootChecksDefinition | None = None,
) -> disks.Outcome:
    previous = State(known=known, disk_levels=levels or {}, disk_recent=recent or {})

    return disks.events(t, previous, tuple(samples), NOW, definition or BootChecksDefinition())


def test_a_disk_with_room_says_nothing() -> None:
    done = run(disk(1485.15))

    assert done.events == []
    assert done.levels == {VIDEO: disks.NORMAL}


def test_crossing_the_percent_is_told_once_and_shows() -> None:
    done = run(disk(1655))

    assert [(event.kind, event.urgent) for event in done.events] == [("disk", False)]
    assert done.events[0].line.startswith("disk_alert:")
    assert done.levels == {VIDEO: disks.ALERT}


def test_a_disk_that_stays_in_alert_is_not_told_again() -> None:
    again = run(disk(1660), levels={VIDEO: disks.ALERT})

    assert again.events == []
    assert again.levels == {VIDEO: disks.ALERT}


def test_critical_rings() -> None:
    done = run(disk(1800), levels={VIDEO: disks.ALERT})

    assert [(event.kind, event.urgent) for event in done.events] == [("disk", True)]
    assert done.events[0].line.startswith("disk_critical:")
    assert done.levels == {VIDEO: disks.CRITICAL}


def test_from_normal_straight_to_critical_is_told_critical_only() -> None:
    done = run(disk(1830))

    assert len(done.events) == 1 and done.events[0].urgent


def test_a_critical_disk_that_comes_down_to_alert_says_nothing() -> None:
    done = run(disk(1700), levels={VIDEO: disks.CRITICAL})

    assert done.events == []
    assert done.levels == {VIDEO: disks.ALERT}


def test_between_alert_and_recovery_nothing_is_said_then_back_to_normal_is() -> None:
    held = run(disk(1600), levels={VIDEO: disks.ALERT})  # 87.3 %: under 90, not under 85
    assert held.events == [] and held.levels == {VIDEO: disks.ALERT}

    back = run(disk(1500), levels={VIDEO: disks.ALERT})  # 81.8 %, 333 GB free
    assert [event.line.split(":")[0] for event in back.events] == ["disk_recovered"]
    assert not back.events[0].urgent
    assert back.levels == {VIDEO: disks.NORMAL}


def test_recovery_also_needs_the_free_space_on_a_big_disk() -> None:
    # 84 % but only 240 GB free of 1500 GB: under 85 %, not over 250 GB free.
    done = run(disk(1260, total=1500), levels={VIDEO: disks.ALERT})

    assert done.events == [] and done.levels == {VIDEO: disks.ALERT}


def test_free_space_in_gb_judges_a_big_disk() -> None:
    done = run(disk(1640))  # 89.4 %, 193.6 GB free

    assert done.levels == {VIDEO: disks.ALERT}
    assert done.events[0].line.startswith("disk_alert:")


def test_free_space_in_gb_never_judges_a_small_volume() -> None:
    done = run(disk(40, total=50, point="/media/Documents"))  # 80 %, 10 GB free

    assert done.events == []
    assert done.levels == {"/media/Documents": disks.NORMAL}


def test_a_small_volume_still_follows_the_percent() -> None:
    done = run(disk(46, total=50, point="/media/Documents"))  # 92 %

    assert done.levels == {"/media/Documents": disks.ALERT}


def test_filling_fast_is_told_before_the_percent_is_reached() -> None:
    # +80 GB in two hours (40 GB/h), 233.6 GB free: full in about 5.8 h, under the 6 h of the declaration.
    recent = {VIDEO: [[(NOW - timedelta(minutes=30 * step)).isoformat(), 1600 - 20 * step] for step in (1, 2, 3, 4)]}
    done = run(disk(1600), recent=recent)

    assert done.levels == {VIDEO: disks.ALERT}
    assert done.events[0].line.startswith("disk_rate:")
    assert "rate=40" in done.events[0].line and "hours=6" in done.events[0].line


def test_filling_fast_with_plenty_of_room_is_not_told() -> None:
    # same rate but 400 GB free: more than the 300 GB the rate rule needs.
    recent = {VIDEO: [[(NOW - timedelta(minutes=30 * step)).isoformat(), 1433 - 20 * step] for step in (1, 2, 3, 4)]}
    done = run(disk(1433), recent=recent)

    assert done.events == [] and done.levels == {VIDEO: disks.NORMAL}


def test_too_few_readings_say_no_rate() -> None:
    recent = {VIDEO: [[(NOW - timedelta(minutes=15)).isoformat(), 1500]]}
    done = run(disk(1600), recent=recent)

    assert done.events == []


def test_the_first_pass_of_a_fresh_install_only_notes() -> None:
    done = run(disk(1800), known=False)

    assert done.events == []
    assert done.levels == {VIDEO: disks.CRITICAL}


def test_a_disk_not_read_keeps_its_level() -> None:
    done = run(levels={VIDEO: disks.ALERT})

    assert done.events == [] and done.levels == {VIDEO: disks.ALERT}


def test_the_readings_are_kept_and_bounded() -> None:
    recent = {VIDEO: [[(NOW - timedelta(minutes=10 * step)).isoformat(), 1400.0] for step in range(1, 40)]}
    done = run(disk(1400), recent=recent)

    assert len(done.recent[VIDEO]) <= disks.KEPT_POINTS
    assert done.recent[VIDEO][-1][1] == 1400


def test_alerts_can_be_switched_off() -> None:
    done = run(disk(1800), definition=BootChecksDefinition(data_disk_alerts=False))

    assert done.events == []


def test_the_state_keeps_levels_and_readings(tmp_path) -> None:
    write_state(tmp_path, State(known=True, disk_levels={VIDEO: disks.ALERT}, disk_recent={VIDEO: [["2026-12-05T11:45:00+00:00", 1600.5]]}))
    read = read_state(tmp_path)

    assert read.disk_levels == {VIDEO: disks.ALERT}
    assert read.disk_recent == {VIDEO: [["2026-12-05T11:45:00+00:00", 1600.5]]}


def test_an_old_state_without_disks_is_read(tmp_path) -> None:
    (tmp_path / "notify").mkdir()
    (tmp_path / "notify" / "state.json").write_text('{"score": 90, "findings": []}', encoding="utf-8")
    read = read_state(tmp_path)

    assert read.known and read.disk_levels == {} and read.disk_recent == {}


def test_the_thresholds_are_declared_and_have_defaults(tmp_path) -> None:
    declared = tmp_path / "boot_checks.yml"
    declared.write_text("data_disk_free_gb: 150\ndata_disk_alerts: false\n", encoding="utf-8")
    loaded = load_boot_checks_yaml(declared)
    defaults = BootChecksDefinition()

    assert loaded.data_disk_free_gb == 150 and loaded.data_disk_alerts is False
    assert (defaults.data_disk_free_gb, defaults.data_disk_critical_percent, defaults.data_disk_critical_free_gb) == (200, 97, 100)
    assert (defaults.data_disk_recovery_percent, defaults.data_disk_recovery_free_gb) == (85, 250)
    assert (defaults.data_disk_rate_hours, defaults.data_disk_rate_free_gb) == (6, 300)
