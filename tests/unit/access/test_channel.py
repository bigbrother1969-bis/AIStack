"""The channel caps the profile (`ADR-0038` § 7): the identity gives it, the channel can only lower it."""

from __future__ import annotations

import pytest

from aistack.access.channel import capped
from aistack.access.model import ADMIN, ADVANCED, ANONYMOUS, RANK, USER


@pytest.mark.parametrize(
    ("profile", "on_lan", "expected"),
    [
        (ADMIN, True, ADMIN),
        (ADMIN, False, ADVANCED),
        (ADVANCED, True, ADVANCED),
        (ADVANCED, False, ADVANCED),
        (USER, True, USER),
        (USER, False, USER),
        (None, True, None),
        (None, False, None),
    ],
)
def test_only_an_administrator_off_the_local_network_is_lowered(profile, on_lan, expected):
    assert capped(profile, on_lan) == expected


@pytest.mark.parametrize("on_lan", [True, False])
@pytest.mark.parametrize("profile", [ANONYMOUS, USER, ADVANCED, ADMIN])
def test_the_channel_never_raises_a_profile(profile, on_lan):
    lowered = capped(profile, on_lan)

    assert lowered is not None and RANK[lowered] <= RANK[profile]
