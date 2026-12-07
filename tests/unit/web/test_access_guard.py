"""
The guard that asks the access table (`ADR-0038`, B2): who is let into a screen, who is sent to sign in, who is refused.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request

from aistack.authentication.profiles import ProfileStore
from aistack.authentication.sessions import OIDC, Session
from aistack.i18n import translator_for
from aistack.web.access import NOT_ALLOWED, access_table, screen_access
from aistack.web.authentication import Refused, SignInRequired
from aistack.web.exposure import Listeners
from tests.unit.authentication_fake import DEFINITION

ADMINS = "aistack_admins"
ADVANCEDS = "aistack_advanced"


def session(groups: tuple[str, ...] = ()) -> Session:
    return Session(subject="s", name="Ada", email="ada@example.com", groups=groups, method=OIDC, id_token="", csrf="c")


class Where:
    """A request for one screen, with the two files the table is read from."""

    def __init__(self, tmp_path: Path) -> None:
        self.profiles = ProfileStore(tmp_path / "profiles.sqlite3")
        self.cmdb = tmp_path / "cmdb_probe_targets.yml"
        self.owner = tmp_path / "access_owner.yml"
        self.state = SimpleNamespace(
            authentication=SimpleNamespace(
                definition=replace(DEFINITION, admin_group=ADMINS, advanced_group=ADVANCEDS), profiles=self.profiles
            ),
            paths=SimpleNamespace(cmdb_probe_targets=self.cmdb, access_owner=self.owner),
            listeners=Listeners(public_port=8183, lan_port=8186),
        )

    def request(self, who: Session | None, path: str = "/security/") -> Request:
        return cast(
            Request,
            SimpleNamespace(
                # On the LAN listener, where an administrator is one (ADR-0038 § 7).
                scope={"aistack_session": who, "server": ("testserver", 8186)},
                app=SimpleNamespace(state=self.state),
                method="GET",
                url=SimpleNamespace(path=path, query=""),
                headers={},
                cookies={},
            ),
        )

    def ask(self, entry: str, who: Session | None, path: str = "/security/") -> None:
        screen_access(entry).dependency(self.request(who, path))

    def write(self, text: str, bump: int = 0) -> None:
        self.owner.write_text(text, encoding="utf-8")
        stat = self.owner.stat()
        os.utime(self.owner, ns=(stat.st_atime_ns, stat.st_mtime_ns + bump))


@pytest.fixture
def where(tmp_path: Path) -> Where:
    return Where(tmp_path)


def test_nobody_is_sent_to_sign_in(where: Where):
    with pytest.raises(SignInRequired) as asked:
        where.ask("security", None)

    assert asked.value.next_path == "/security/"


def test_a_user_is_refused_what_is_kept_for_advanced_people(where: Where):
    with pytest.raises(Refused) as refused:
        where.ask("security", session(("family",)))

    assert refused.value.reason == NOT_ALLOWED


@pytest.mark.parametrize("groups", [(ADVANCEDS,), (ADMINS,)])
def test_an_advanced_person_and_an_administrator_read_it(where: Where, groups: tuple[str, ...]):
    where.ask("security", session(groups))


def test_a_user_reads_the_simplified_console_and_asks_a_question(where: Where):
    where.ask("simple", session(), "/simple")
    where.ask("ask", session(), "/ask/")


def test_an_administrator_reaches_what_nothing_ships_open(where: Where):
    where.ask("priority", session((ADMINS,)), "/priority/")

    with pytest.raises(Refused):
        where.ask("priority", session((ADVANCEDS,)), "/priority/")


def test_an_entry_open_to_everyone_needs_no_session(where: Where):
    where.ask("help", None, "/help")


def test_a_revoked_person_is_refused(where: Where):
    where.profiles.revoke("ada@example.com", by="owner")

    with pytest.raises(Refused):
        where.ask("simple", session((ADVANCEDS,)), "/simple")


def test_an_administrator_can_close_what_ships_open(where: Where):
    where.write("access:\n  security: []\n")

    with pytest.raises(Refused):
        where.ask("security", session((ADVANCEDS,)))

    where.ask("security", session((ADMINS,)))


def test_an_administrator_can_open_a_screen_to_users_but_never_beyond_its_code(where: Where):
    where.write("access:\n  health: [user]\n  priority: [user, advanced]\n  security: [anonymous, user, advanced]\n")

    where.ask("health", session(), "/health.html")

    with pytest.raises(Refused):
        where.ask("priority", session(), "/priority/")

    with pytest.raises(Refused):
        where.ask("security", session())

    with pytest.raises(SignInRequired):
        where.ask("security", None)


def test_the_choices_are_read_again_when_the_file_changes(where: Where):
    where.ask("security", session((ADVANCEDS,)))
    first = access_table(where.request(None))

    where.write("access:\n  security: []\n", bump=10_000_000_000)

    assert access_table(where.request(None)) is not first
    with pytest.raises(Refused):
        where.ask("security", session((ADVANCEDS,)))


def test_the_table_is_kept_while_the_files_do_not_change(where: Where):
    assert access_table(where.request(None)) is access_table(where.request(None))


def test_a_file_that_cannot_be_read_never_shuts_anyone_out(where: Where):
    where.write("access:\n  security: [root]\n")
    where.cmdb.write_text("targets: [", encoding="utf-8")

    where.ask("security", session((ADVANCEDS,)))
    where.ask("security", session((ADMINS,)))


def test_the_services_of_the_house_come_from_the_probe_targets(where: Where):
    where.cmdb.write_text(
        'targets:\n  - name: Jellyfin\n    url: https://j.example.org\n    category: "Divertissement & Bureau"\n',
        encoding="utf-8",
    )
    where.write("access:\n  service:jellyfin: [user]\n")

    table = access_table(where.request(None))

    assert table.allows("service:jellyfin", "user") and not table.allows("service:jellyfin", "anonymous")


def test_the_refusal_is_said_in_both_languages_and_names_the_administrators():
    for language in ("fr", "en"):
        assert ADMINS in translator_for(language)(NOT_ALLOWED)
