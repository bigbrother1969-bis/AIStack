"""
Le profil « advanced » (ADR-0038, B0) : sa résolution, son droit de lecture et son attribution dans Paramètres.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request

from aistack.authentication.definition import (
    DEFAULT_ADVANCED_GROUP,
    DEFAULT_DEFINITION,
    load_authentication_yaml,
)
from aistack.authentication.profiles import ADMIN as STORED_ADMIN
from aistack.authentication.profiles import ADVANCED as STORED_ADVANCED
from aistack.authentication.profiles import USER as STORED_USER
from aistack.authentication.profiles import ProfileStore
from aistack.authentication.sessions import LOCAL, OIDC, Session
from aistack.i18n import translator_for
from aistack.web.authentication import (
    ADMIN,
    ADVANCED,
    USER,
    Refused,
    SignInRequired,
    at_least,
    profile_of,
    require_advanced,
    resolved_profile,
)
from aistack.web.profiles import _options, assign
from tests.unit.authentication_fake import DEFINITION

ADMINS = "aistack_admins"
ADVANCEDS = "aistack_advanced"


def session(groups: tuple[str, ...] = (), email: str = "ada@example.com", method: str = OIDC) -> Session:
    return Session(subject="s", name="Ada", email=email, groups=groups, method=method, id_token="", csrf="c")


def test_the_profiles_are_spelled_the_same_in_the_store_and_in_the_web_layer():
    assert (STORED_ADMIN, STORED_ADVANCED, STORED_USER) == (ADMIN, ADVANCED, USER)


def test_the_advanced_group_makes_an_advanced_person():
    assert profile_of(session((ADVANCEDS,)), ADMINS, ADVANCEDS) == ADVANCED


def test_the_admin_group_wins_over_the_advanced_one():
    assert profile_of(session((ADVANCEDS, ADMINS)), ADMINS, ADVANCEDS) == ADMIN


def test_without_a_group_declared_nobody_is_advanced_by_group():
    assert profile_of(session((ADVANCEDS,)), ADMINS) == USER
    assert profile_of(session(("family",)), ADMINS, ADVANCEDS) == USER


def test_the_local_account_stays_an_administrator():
    assert profile_of(session(method=LOCAL, email=""), ADMINS, ADVANCEDS) == ADMIN


def test_an_individual_assignment_gives_the_advanced_profile(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "profiles.sqlite3")
    profiles.assign("ada@example.com", ADVANCED, by="owner")

    assert resolved_profile(session(), ADMINS, profiles, ADVANCEDS) == ADVANCED


def test_an_individual_assignment_wins_over_the_advanced_group(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "profiles.sqlite3")
    profiles.assign("ada@example.com", USER, by="owner")

    assert resolved_profile(session((ADVANCEDS,)), ADMINS, profiles, ADVANCEDS) == USER


def test_a_revoked_account_is_nobody_even_in_the_advanced_group(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "profiles.sqlite3")
    profiles.revoke("ada@example.com", by="owner")

    assert resolved_profile(session((ADVANCEDS,)), ADMINS, profiles, ADVANCEDS) is None


@pytest.mark.parametrize(
    ("profile", "minimum", "expected"),
    [
        (ADMIN, ADVANCED, True),
        (ADVANCED, ADVANCED, True),
        (USER, ADVANCED, False),
        (None, USER, False),
        ("unknown", USER, False),
        (ADVANCED, ADMIN, False),
    ],
)
def test_the_profiles_are_ordered_user_advanced_admin(profile: str | None, minimum: str, expected: bool):
    assert at_least(profile, minimum) is expected


def request_of(who: Session | None, profiles: ProfileStore) -> Request:
    authentication = SimpleNamespace(
        definition=replace(DEFINITION, admin_group=ADMINS, advanced_group=ADVANCEDS),
        profiles=profiles,
    )

    return cast(
        Request,
        SimpleNamespace(
            scope={"aistack_session": who},
            app=SimpleNamespace(state=SimpleNamespace(authentication=authentication)),
            method="GET",
            url=SimpleNamespace(path="/security/", query=""),
            headers={},
            cookies={},
        ),
    )


def test_nobody_is_sent_to_sign_in(tmp_path: Path):
    with pytest.raises(SignInRequired) as asked:
        require_advanced(request_of(None, ProfileStore(tmp_path / "p.sqlite3")))

    assert asked.value.next_path == "/security/"


def test_a_user_is_refused_with_its_reason(tmp_path: Path):
    with pytest.raises(Refused) as refused:
        require_advanced(request_of(session(("family",)), ProfileStore(tmp_path / "p.sqlite3")))

    assert refused.value.reason == "auth.forbidden.not_advanced"


def test_a_revoked_person_is_refused(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "p.sqlite3")
    profiles.revoke("ada@example.com", by="owner")

    with pytest.raises(Refused):
        require_advanced(request_of(session((ADVANCEDS,)), profiles))


@pytest.mark.parametrize("groups", [(ADVANCEDS,), (ADMINS,)])
def test_an_advanced_person_and_an_administrator_read(tmp_path: Path, groups: tuple[str, ...]):
    require_advanced(request_of(session(groups), ProfileStore(tmp_path / "p.sqlite3")))


def test_the_reason_is_in_both_catalogs():
    for language in ("fr", "en"):
        said = translator_for(language)("auth.forbidden.not_advanced")

        assert "aistack_advanced" in said


def test_an_old_file_without_the_group_keeps_its_default(tmp_path: Path):
    kept = load_authentication_yaml(DEFAULT_DEFINITION)
    old = tmp_path / "authentication.yml"
    old.write_text(
        "\n".join(
            line
            for line in DEFAULT_DEFINITION.read_text(encoding="utf-8").splitlines()
            if not line.startswith("advanced_group")
        )
        + "\n",
        encoding="utf-8",
    )

    assert kept.advanced_group == DEFAULT_ADVANCED_GROUP == ADVANCEDS
    assert load_authentication_yaml(old).advanced_group == DEFAULT_ADVANCED_GROUP


def test_settings_offers_the_profile_and_accepts_it(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "p.sqlite3")
    request = request_of(session((ADMINS,), email="owner@example.com"), profiles)

    assert '<option value="advanced" selected>' in _options(translator_for("fr"), ADVANCED)

    answered = assign(request, "Lukas@Example.com", ADVANCED)

    assert "profile=assigned" in answered.headers["location"]
    assert profiles.profile_for("lukas@example.com") == ADVANCED


def test_settings_still_refuses_a_profile_that_does_not_exist(tmp_path: Path):
    profiles = ProfileStore(tmp_path / "p.sqlite3")

    answered = assign(request_of(session((ADMINS,)), profiles), "lukas@example.com", "root")

    assert "profile=empty" in answered.headers["location"]
    assert profiles.profile_for("lukas@example.com") is None
