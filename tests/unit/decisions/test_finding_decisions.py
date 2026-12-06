from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import pytest

from aistack.decisions import decision as d

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
REF = "security:exposure.undeclared.8187"


def test_a_finding_with_no_decision_is_visible() -> None:
    assert d.state(None, 1, NOW) == d.VISIBLE


def test_snooze_hides_until_the_end_then_shows_again() -> None:
    decision = d.snooze(REF, 1, 7, "fabrice", NOW)

    assert d.state(decision, 1, NOW + timedelta(days=6, hours=23)) == d.SET_ASIDE
    assert d.state(decision, 1, NOW + timedelta(days=7)) == d.VISIBLE
    assert d.state(decision, 1, NOW + timedelta(days=30)) == d.VISIBLE


@pytest.mark.parametrize("days", [1, 7, 30])
def test_the_three_snooze_durations(days: int) -> None:
    assert d.snooze(REF, 1, days, "f", NOW).until == NOW + timedelta(days=days)


@pytest.mark.parametrize("days", [0, 2, 14, 90])
def test_any_other_duration_is_refused(days: int) -> None:
    with pytest.raises(ValueError, match="set aside for"):
        d.snooze(REF, 1, days, "f", NOW)


def test_done_hides_for_two_passes_only() -> None:
    decision = d.done(REF, 1, "f", NOW)

    assert d.state(decision, 1, NOW + timedelta(minutes=29)) == d.SET_ASIDE
    assert d.state(decision, 1, NOW + timedelta(minutes=30)) == d.VISIBLE


def test_accept_hides_for_ninety_days_then_is_due() -> None:
    decision = d.accept(REF, 1, "relais TV, voulu", "fabrice", NOW)

    assert decision.reason == "relais TV, voulu"
    assert d.state(decision, 1, NOW + timedelta(days=89)) == d.SET_ASIDE
    assert d.state(decision, 1, NOW + timedelta(days=90)) == d.DUE
    assert d.state(decision, 1, NOW + timedelta(days=400)) == d.DUE


def test_accept_needs_a_reason() -> None:
    for reason in ("", "   "):
        with pytest.raises(ValueError, match="reason"):
            d.accept(REF, 1, reason, "f", NOW)


def test_a_grave_finding_cannot_be_accepted() -> None:
    with pytest.raises(d.NotAcceptable):
        d.accept("boot_checks:msi:downloads", 3, "voulu", "f", NOW, acceptable=False)


@pytest.mark.parametrize("make", [
    lambda: d.snooze(REF, 1, 7, "f", NOW),
    lambda: d.done(REF, 1, "f", NOW),
    lambda: d.accept(REF, 1, "voulu", "f", NOW),
])
def test_a_finding_that_got_worse_is_shown_again(make: Callable[[], d.Decision]) -> None:
    decision = make()

    assert d.state(decision, 1, NOW + timedelta(minutes=1)) == d.SET_ASIDE
    assert d.state(decision, 2, NOW + timedelta(minutes=1)) == d.VISIBLE


def test_a_finding_that_got_better_stays_set_aside() -> None:
    decision = d.snooze(REF, 2, 7, "f", NOW)

    assert d.state(decision, 1, NOW + timedelta(days=1)) == d.SET_ASIDE


def test_states_answers_for_each_finding_of_a_pass() -> None:
    decisions = {REF: d.snooze(REF, 1, 7, "f", NOW)}
    found = [(REF, 1), ("security:other", 1), (REF + "x", 1)]

    assert d.states(found, decisions, NOW + timedelta(days=1)) == {
        REF: d.SET_ASIDE,
        "security:other": d.VISIBLE,
        REF + "x": d.VISIBLE,
    }


def test_prune_forgets_old_expired_snoozes_but_never_an_acceptance() -> None:
    long_ago = d.snooze("a", 1, 1, "f", NOW)  # ended after 1 day: 35 days before `later`
    just_ended = d.snooze("b", 1, 30, "f", NOW)  # ended after 30 days: 6 days before `later`
    acceptance = d.accept("c", 1, "voulu", "f", NOW)
    later = NOW + timedelta(days=36)

    kept = d.prune({"a": long_ago, "b": just_ended, "c": acceptance}, later)

    assert set(kept) == {"b", "c"}


def test_prune_keeps_what_ended_less_than_a_week_ago() -> None:
    snoozed = d.snooze("a", 1, 7, "f", NOW)

    assert "a" in d.prune({"a": snoozed}, NOW + timedelta(days=7, hours=23))
    assert "a" not in d.prune({"a": snoozed}, NOW + timedelta(days=14, hours=1))


def test_a_clock_without_a_time_zone_is_refused() -> None:
    naive = datetime(2026, 12, 6, 12, 0)

    with pytest.raises(ValueError, match="time zone"):
        d.snooze(REF, 1, 7, "f", naive)

    with pytest.raises(ValueError, match="time zone"):
        d.state(None, 1, naive)


def test_a_decision_is_checked_when_built() -> None:
    with pytest.raises(ValueError, match="names the finding"):
        d.Decision(" ", d.SNOOZE, 1, "f", NOW, NOW + timedelta(days=1))

    with pytest.raises(ValueError, match="unknown decision"):
        d.Decision(REF, "ignore", 1, "f", NOW, NOW + timedelta(days=1))

    with pytest.raises(ValueError, match="not negative"):
        d.Decision(REF, d.SNOOZE, -1, "f", NOW, NOW + timedelta(days=1))

    with pytest.raises(ValueError, match="ends after"):
        d.Decision(REF, d.SNOOZE, 1, "f", NOW, NOW)
