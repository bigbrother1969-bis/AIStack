from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from aistack.access.exposure import (
    HOST_PREFIX,
    Gap,
    Measure,
    Snapshot,
    Wishes,
    find_gaps,
    host_of,
    judge,
    measure_host,
    outside_entries,
    parse_snapshot,
    wildcards,
)
from aistack.access.model import ANONYMOUS, SCREEN, SERVICE, Entry

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)

TEXT = """\
# aistack-collected-at: 2026-12-23T09:57:34+00:00
source: /etc/cloudflared/config.yml
rules: 7
catch-all: status-404
rule: app aistack.persiaut-family.fr -
rule: status-403 vault.persiaut-family.fr ^/admin
rule: app vault.persiaut-family.fr -
rule: app *.persiaut-consulting.eu -
rule: status-403 gitea.persiaut-family.fr -
rule: other odd.persiaut-family.fr -
rule: status-404 - -
"""


def service(slug: str, url: str) -> Entry:
    return Entry(
        id=f"service:{slug}", kind=SERVICE, lowest=ANONYMOUS, name=slug, url=url
    )


def test_parse_reads_rules_in_order() -> None:
    snapshot = parse_snapshot(TEXT)

    assert snapshot.collected_at == datetime(
        2026, 12, 23, 9, 57, 34, tzinfo=timezone.utc
    )
    assert [rule.hostname for rule in snapshot.rules] == [
        "aistack.persiaut-family.fr",
        "vault.persiaut-family.fr",
        "vault.persiaut-family.fr",
        "*.persiaut-consulting.eu",
        "gitea.persiaut-family.fr",
        "odd.persiaut-family.fr",
        "",
    ]
    assert snapshot.rules[1].path == "^/admin"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "rules: 1\nrule: app a.b.c -\n",
        "# aistack-collected-at: not-a-date\nrule: app a.b.c -\n",
        "# aistack-collected-at: 2026-12-23T09:00:00\nrule: app a.b.c -\n",
        "# aistack-collected-at: 2026-12-23T09:00:00+00:00\nrules: 0\n",
        "# aistack-collected-at: 2026-12-23T09:00:00+00:00\nrules: 3\nrule: app a.b.c -\n",
        "# aistack-collected-at: 2026-12-23T09:00:00+00:00\nrules: x\nrule: app a.b.c -\n",
        "# aistack-collected-at: 2026-12-23T09:00:00+00:00\nrule: app\n",
    ],
)
def test_parse_refuses_what_is_not_whole(text: str) -> None:
    with pytest.raises(ValueError):
        parse_snapshot(text)


def test_fresh_window() -> None:
    snapshot = parse_snapshot(TEXT)

    assert snapshot.fresh(snapshot.collected_at + timedelta(minutes=29))
    assert not snapshot.fresh(snapshot.collected_at + timedelta(minutes=31))
    assert snapshot.fresh(snapshot.collected_at - timedelta(minutes=1))
    assert not snapshot.fresh(snapshot.collected_at - timedelta(minutes=10))


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://Vault.persiaut-family.fr/x", "vault.persiaut-family.fr"),
        ("http://192.168.1.10:8080", "192.168.1.10"),
        ("jellyfin.persiaut-family.fr", "jellyfin.persiaut-family.fr"),
        ("", None),
    ],
)
def test_host_of(url: str, host: str | None) -> None:
    assert host_of(url) == host


def test_measure_first_match_wins() -> None:
    snapshot = parse_snapshot(TEXT)

    assert measure_host(snapshot, "aistack.persiaut-family.fr") is Measure.INTERNET
    assert measure_host(snapshot, "gitea.persiaut-family.fr") is Measure.PRIVATE
    assert measure_host(snapshot, "unknown.persiaut-family.fr") is Measure.ABSENT
    assert measure_host(snapshot, "odd.persiaut-family.fr") is Measure.OTHER


def test_measure_path_rule_comes_before_app_rule() -> None:
    snapshot = parse_snapshot(TEXT)

    assert measure_host(snapshot, "vault.persiaut-family.fr", "/") is Measure.INTERNET
    assert (
        measure_host(snapshot, "vault.persiaut-family.fr", "/admin") is Measure.PRIVATE
    )
    assert (
        measure_host(snapshot, "vault.persiaut-family.fr", "/admin/users")
        is Measure.PRIVATE
    )


def test_measure_wildcard_does_not_take_the_bare_domain() -> None:
    snapshot = parse_snapshot(TEXT)

    assert measure_host(snapshot, "www.persiaut-consulting.eu") is Measure.INTERNET
    assert measure_host(snapshot, "persiaut-consulting.eu") is Measure.ABSENT


def test_measure_off_tunnel_and_not_measured() -> None:
    snapshot = parse_snapshot(TEXT)

    assert measure_host(snapshot, "192.168.1.10") is Measure.OFF_TUNNEL
    assert measure_host(snapshot, "localhost") is Measure.OFF_TUNNEL
    assert measure_host(snapshot, None) is Measure.OFF_TUNNEL
    assert measure_host(None, "aistack.persiaut-family.fr") is Measure.NOT_MEASURED


def test_ceiling_asking_is_not_enough() -> None:
    wishes = Wishes(
        internet=frozenset({"service:a"}), own_account=frozenset({"service:b"})
    )

    assert wishes.asked("service:a") and not wishes.wanted("service:a")
    assert not wishes.may_open("service:a")
    assert not wishes.asked("service:b") and not wishes.wanted("service:b")
    assert Wishes(
        internet=frozenset({"service:b"}), own_account=frozenset({"service:b"})
    ).wanted("service:b")


def test_judge_names_every_kind_of_gap() -> None:
    snapshot = parse_snapshot(TEXT)
    wishes = Wishes(
        internet=frozenset({"service:aistack", "service:gitea", "service:noaccount"}),
        own_account=frozenset({"service:aistack", "service:gitea", "service:vault"}),
        admin_paths={"service:vault": ("/admin",)},
    )
    entries = [
        service("aistack", "https://aistack.persiaut-family.fr"),
        service("gitea", "https://gitea.persiaut-family.fr"),
        service("vault", "https://vault.persiaut-family.fr"),
        service("noaccount", "https://unknown.persiaut-family.fr"),
        Entry(id="screen:x", kind=SCREEN, lowest=ANONYMOUS, prefix="/x"),
    ]

    rows = {row.entry.id: row for row in judge(entries, snapshot, wishes)}

    assert "screen:x" not in rows
    assert rows["service:aistack"].gaps == ()
    assert rows["service:gitea"].gaps == (Gap.NOT_OPEN,)
    assert rows["service:vault"].gaps == (Gap.EXPOSED,)
    assert rows["service:noaccount"].gaps == (Gap.NOT_ALLOWED,)
    assert [row.entry.id for row in find_gaps(rows.values())] == [
        "service:gitea",
        "service:vault",
        "service:noaccount",
    ]


def test_admin_path_open_is_seen() -> None:
    open_text = TEXT.replace(
        "rule: status-403 vault.persiaut-family.fr ^/admin\n", ""
    ).replace("rules: 7", "rules: 6")
    wishes = Wishes(
        internet=frozenset({"service:vault"}),
        own_account=frozenset({"service:vault"}),
        admin_paths={"service:vault": ("/admin",)},
    )
    entries = [service("vault", "https://vault.persiaut-family.fr")]

    guarded = judge(entries, parse_snapshot(TEXT), wishes)[0]
    open_ = judge(entries, parse_snapshot(open_text), wishes)[0]

    assert guarded.gaps == ()
    assert open_.gaps == (Gap.ADMIN_OPEN,)


def test_without_snapshot_nothing_is_judged() -> None:
    wishes = Wishes(
        internet=frozenset({"service:a"}), own_account=frozenset({"service:a"})
    )
    row = judge([service("a", "https://a.b.fr")], None, wishes)[0]

    assert row.measure is Measure.NOT_MEASURED
    assert not row.judged
    assert row.gaps == ()


def test_snapshot_type() -> None:
    assert isinstance(parse_snapshot(TEXT), Snapshot)


def test_public_by_design_passes_the_ceiling_like_an_account_of_its_own() -> None:
    wishes = Wishes(
        internet=frozenset({"service:site", "service:tool", "service:both"}),
        own_account=frozenset({"service:both"}),
        public_by_design=frozenset({"service:site", "service:both"}),
    )

    assert wishes.protection("service:site") == "design"
    assert wishes.protection("service:both") == "own"
    assert wishes.protection("service:tool") == "none"
    assert (
        wishes.wanted("service:site")
        and wishes.wanted("service:both")
        and not wishes.wanted("service:tool")
    )


def test_a_public_site_open_on_the_internet_is_as_wanted() -> None:
    snapshot = parse_snapshot(TEXT)
    wishes = Wishes(
        internet=frozenset({"service:aistack"}),
        public_by_design=frozenset({"service:aistack"}),
    )
    row = judge(
        [service("aistack", "https://aistack.persiaut-family.fr")], snapshot, wishes
    )[0]

    assert row.protection == "design" and row.wanted and row.gaps == ()


def test_names_no_service_carries_become_pseudo_services_in_the_order_of_the_rules() -> (
    None
):
    snapshot = parse_snapshot(TEXT)
    entries = [service("aistack", "https://aistack.persiaut-family.fr")]
    named = outside_entries(entries, snapshot)

    assert [entry.id for entry in named] == [
        f"{HOST_PREFIX}vault.persiaut-family.fr",
        f"{HOST_PREFIX}gitea.persiaut-family.fr",
        f"{HOST_PREFIX}odd.persiaut-family.fr",
    ]  # no wildcard, no path rule, no name a service carries
    assert outside_entries(entries, None) == []


def test_wildcards_are_listed_apart() -> None:
    assert wildcards(parse_snapshot(TEXT)) == ["*.persiaut-consulting.eu"]
    assert wildcards(None) == []


def test_a_name_is_managed_once_classed_or_asked_for() -> None:
    assert not Wishes().managed("host:x.example.org")
    assert Wishes(own_account=frozenset({"host:x.example.org"})).managed(
        "host:x.example.org"
    )
    assert Wishes(internet=frozenset({"host:x.example.org"})).managed(
        "host:x.example.org"
    )


def test_an_unmanaged_name_is_measured_but_never_judged() -> None:
    snapshot = parse_snapshot(TEXT)
    named = outside_entries([], snapshot)
    [vault, *_rest] = judge(named, snapshot, Wishes())

    assert vault.measure is Measure.INTERNET and vault.gaps == ()

    [again, *_] = judge(
        named, snapshot, Wishes(public_by_design=frozenset({vault.entry.id}))
    )

    assert again.gaps == (Gap.EXPOSED,)
