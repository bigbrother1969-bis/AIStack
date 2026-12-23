"""The exposure page's form read back into wishes (`ADR-0038` § 7, X4)."""

from __future__ import annotations

from aistack.access.exposure import Wishes
from aistack.access.exposure_form import (
    class_name,
    describe_changes,
    internet_name,
    wishes_from_form,
)
from aistack.access.model import ANONYMOUS, SERVICE, Entry

ENTRIES = [
    Entry(
        id=f"service:{slug}",
        kind=SERVICE,
        lowest=ANONYMOUS,
        name=slug,
        url=f"https://{slug}.example.org",
    )
    for slug in ("jellyfin", "site", "pdf")
]


def test_the_form_says_the_class_and_the_wish_of_each_service() -> None:
    fields = {
        class_name("service:jellyfin"): "own",
        internet_name("service:jellyfin"): "on",
        class_name("service:site"): "design",
        internet_name("service:site"): "on",
        class_name("service:pdf"): "none",
    }

    wishes, refused = wishes_from_form(ENTRIES, fields, Wishes())

    assert wishes.internet == {"service:jellyfin", "service:site"}
    assert wishes.own_account == {"service:jellyfin"} and wishes.public_by_design == {
        "service:site"
    }
    assert refused == ()


def test_a_request_without_protection_is_refused_and_said() -> None:
    fields = {
        class_name("service:pdf"): "none",
        internet_name("service:pdf"): "on",
        internet_name("service:site"): "on",
    }

    wishes, refused = wishes_from_form(ENTRIES, fields, Wishes())

    assert wishes.internet == frozenset()
    assert refused == ("service:site", "service:pdf") or set(refused) == {
        "service:pdf",
        "service:site",
    }


def test_a_forged_class_counts_for_nothing() -> None:
    fields = {class_name("service:pdf"): "admin", internet_name("service:pdf"): "on"}

    wishes, refused = wishes_from_form(ENTRIES, fields, Wishes())

    assert wishes == Wishes() and refused == ("service:pdf",)


def test_a_service_the_table_no_longer_knows_is_forgotten_with_its_admin_paths() -> (
    None
):
    previous = Wishes(
        admin_paths={"service:jellyfin": ("/admin",), "service:gone": ("/admin",)}
    )

    wishes, _refused = wishes_from_form(ENTRIES, {}, previous)

    assert dict(wishes.admin_paths) == {"service:jellyfin": ("/admin",)}


def test_changes_are_said_one_phrase_per_service() -> None:
    old = Wishes(internet=frozenset({"service:pdf"}))
    new = Wishes(
        internet=frozenset({"service:jellyfin"}),
        own_account=frozenset({"service:jellyfin"}),
    )

    assert describe_changes(ENTRIES, old, new) == [
        "service:jellyfin class=own +internet",
        "service:pdf -internet",
    ]
    assert describe_changes(ENTRIES, new, new) == []


def test_a_name_outside_the_catalogue_is_classed_like_a_service() -> None:
    host = Entry(
        id="host:accueil.example.org",
        kind=SERVICE,
        lowest=ANONYMOUS,
        name="accueil.example.org",
        url="https://accueil.example.org",
    )
    fields = {class_name(host.id): "design", internet_name(host.id): "on"}

    wishes, refused = wishes_from_form([*ENTRIES, host], fields, Wishes())

    assert (
        wishes.public_by_design == {host.id}
        and wishes.internet == {host.id}
        and refused == ()
    )


def test_a_name_not_listed_this_time_keeps_what_was_said() -> None:
    previous = Wishes(
        internet=frozenset({"host:accueil.example.org"}),
        public_by_design=frozenset({"host:accueil.example.org"}),
        admin_paths={"host:accueil.example.org": ("/admin",)},
    )

    wishes, _refused = wishes_from_form(
        ENTRIES, {}, previous
    )  # e.g. no snapshot: the name is not offered

    assert wishes == previous
