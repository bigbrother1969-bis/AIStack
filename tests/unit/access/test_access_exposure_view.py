"""The data of the exposure page (`ADR-0038` § 7, X3): what each service shows and what lies outside the catalogue."""

from __future__ import annotations

from aistack.access.exposure import Wishes, judge, parse_snapshot
from aistack.access.exposure_view import (
    GAP_KEYS,
    MEASURE_KEYS,
    PROTECTION_KEYS,
    build_view,
    script_inputs,
)
from aistack.access.model import ANONYMOUS, SERVICE, Entry, build_table

SNAPSHOT = parse_snapshot(
    "# aistack-collected-at: 2026-12-23T09:57:34+00:00\n"
    "rules: 5\n"
    "rule: app jellyfin.example.org -\n"
    "rule: status-403 gitea.example.org -\n"
    "rule: app accueil.example.org -\n"
    "rule: app *.example.net -\n"
    "rule: status-404 - -\n"
)


def t(key: str, **values: object) -> str:
    return key if not values else f"{key} {values}"


def service(slug: str, category: str = "") -> Entry:
    return Entry(
        id=f"service:{slug}",
        kind=SERVICE,
        lowest=ANONYMOUS,
        name=slug.title(),
        url=f"https://{slug}.example.org",
        category=category,
    )


TABLE = build_table(
    [
        service("jellyfin", "Media"),
        service("gitea", "Outils"),
        service("pdf", "Outils"),
    ],
    {},
)
WISHES = Wishes(
    internet=frozenset({"service:jellyfin", "service:gitea"}),
    own_account=frozenset({"service:jellyfin"}),
)


def rows(view: dict) -> dict[str, dict]:
    return {row["id"]: row for section in view["sections"] for row in section["rows"]}


def test_every_measure_and_every_gap_has_a_text_key() -> None:
    assert all(
        key.startswith("access.exposure.")
        for key in (*MEASURE_KEYS.values(), *GAP_KEYS.values())
    )
    assert len(set(MEASURE_KEYS.values())) == len(MEASURE_KEYS) == 6
    assert len(set(GAP_KEYS.values())) == len(GAP_KEYS) == 4


def test_the_sections_follow_the_categories_of_the_table() -> None:
    view = build_view(TABLE, SNAPSHOT, WISHES, t)

    assert [section["title"] for section in view["sections"]] == ["Media", "Outils"]
    assert view["measured"] and view["when"] == "2026-12-23 09:57 UTC"


def test_a_service_as_wanted_shows_no_gap() -> None:
    row = rows(build_view(TABLE, SNAPSHOT, WISHES, t))["service:jellyfin"]

    assert (
        row["measure"] == "internet"
        and row["wanted"] == "access.exposure.wanted_internet"
    )
    assert row["protection"] == "own" and row["asked"]
    assert (
        row["internet_field"] == "internet__service:jellyfin"
        and row["class_field"] == "class__service:jellyfin"
    )
    assert [value for value, _label in row["classes"]] == ["none", "own", "design"]
    assert row["gaps"] == [] and not row["differs"] and row["judged"]


def test_a_service_asked_for_without_an_account_is_refused_by_the_ceiling() -> None:
    row = rows(build_view(TABLE, SNAPSHOT, WISHES, t))["service:gitea"]

    assert (
        row["measure"] == "private"
        and row["wanted"] == "access.exposure.wanted_private"
    )
    assert row["gaps"] == ["access.exposure.gap.not_allowed"] and row["differs"]


def test_a_service_with_no_rule_is_absent_and_not_a_gap() -> None:
    row = rows(build_view(TABLE, SNAPSHOT, WISHES, t))["service:pdf"]

    assert row["measure"] == "absent" and row["gaps"] == [] and row["judged"]


def test_counts() -> None:
    view = build_view(TABLE, SNAPSHOT, WISHES, t)

    assert (
        view["public"] == 2 and view["gaps"] == 1
    )  # jellyfin and the home page; the home page is not judged


def test_names_of_the_tunnel_that_no_service_carries_are_rows_the_owner_can_class() -> (
    None
):
    view = build_view(TABLE, SNAPSHOT, WISHES, t)
    [row] = view["outside"]

    assert (
        row["id"] == "host:accueil.example.org"
        and row["label"] == "accueil.example.org"
        and row["host"] == ""
    )
    assert (
        row["measure"] == "internet"
        and not row["managed"]
        and row["gaps"] == []
        and not row["differs"]
    )
    assert row["class_field"] == "class__host:accueil.example.org"
    assert [label for _value, label in row["classes"]][
        0
    ] == "access.exposure.protection.unmanaged"
    assert view["unmanaged_open"] == 1


def test_wildcards_are_shown_apart_and_cannot_be_classed() -> None:
    view = build_view(TABLE, SNAPSHOT, WISHES, t)

    assert [(item["host"], item["measure"]) for item in view["jokers"]] == [
        ("*.example.net", "internet")
    ]
    assert all("*" not in row["id"] for row in view["outside"])


def test_a_name_outside_the_catalogue_is_judged_once_the_owner_has_classed_it() -> None:
    wishes = Wishes(public_by_design=frozenset({"host:accueil.example.org"}))
    row = build_view(TABLE, SNAPSHOT, wishes, t)["outside"][0]

    assert (
        row["managed"]
        and row["differs"]
        and row["gaps"] == ["access.exposure.gap.exposed"]
    )
    assert build_view(TABLE, SNAPSHOT, wishes, t)["unmanaged_open"] == 0


def test_the_bad_status_flag_is_carried() -> None:
    assert (
        build_view(TABLE, SNAPSHOT, WISHES, t, status="x", status_bad=True)[
            "status_bad"
        ]
        is True
    )
    assert build_view(TABLE, SNAPSHOT, WISHES, t)["status_bad"] is False


def test_without_a_snapshot_nothing_is_judged() -> None:
    view = build_view(TABLE, None, WISHES, t)

    assert not view["measured"] and view["when"] == "" and view["outside"] == []
    assert view["gaps"] == 0 and view["public"] == 0
    assert all(
        row["measure"] == "not-measured" and not row["judged"]
        for row in rows(view).values()
    )


def test_unreadable_wishes_show_the_measure_alone() -> None:
    view = build_view(TABLE, SNAPSHOT, Wishes(), t, wishes_ok=False)

    assert view["gaps"] == 0 and not view["wishes_ok"]
    assert all(row["gaps"] == [] and not row["judged"] for row in rows(view).values())
    assert rows(view)["service:jellyfin"]["measure"] == "internet"


def test_every_protection_has_a_text_key() -> None:
    assert set(PROTECTION_KEYS) == {"none", "own", "design"}
    assert len(set(PROTECTION_KEYS.values())) == 3


def test_the_script_opens_what_is_wanted_and_closes_the_rest() -> None:
    wishes = Wishes(
        internet=frozenset({"service:jellyfin"}),
        own_account=frozenset({"service:jellyfin"}),
        admin_paths={"service:jellyfin": ("/admin",)},
    )
    entries = [row.entry for row in TABLE.rows]
    public, private, guards = script_inputs(
        judge(entries, SNAPSHOT, wishes), SNAPSHOT, wishes
    ) or ([], [], [])

    assert public == ["jellyfin.example.org"]
    assert private == ["gitea.example.org", "pdf.example.org"]
    assert guards == [("jellyfin.example.org", "/admin")]


def test_no_script_without_a_snapshot() -> None:
    entries = [row.entry for row in TABLE.rows]

    assert script_inputs(judge(entries, None, WISHES), None, WISHES) is None


def test_a_name_on_another_zone_is_not_the_tunnels_business() -> None:
    other = build_table([service("jellyfin")], {})
    foreign = Entry(
        id="service:nas",
        kind=SERVICE,
        lowest=ANONYMOUS,
        name="Nas",
        url="https://nas.other.org",
    )
    table = build_table([*[row.entry for row in other.rows], foreign], {})
    entries = [row.entry for row in table.rows]
    _public, private, _guards = script_inputs(
        judge(entries, SNAPSHOT, Wishes()), SNAPSHOT, Wishes()
    ) or ([], [], [])

    assert "nas.other.org" not in private and "jellyfin.example.org" in private


def _inputs(wishes: Wishes):
    entries = [row.entry for row in TABLE.rows]
    from aistack.access.exposure import outside_entries

    named = outside_entries(entries, SNAPSHOT)

    return script_inputs(judge([*entries, *named], SNAPSHOT, wishes), SNAPSHOT, wishes)


def test_the_script_does_not_touch_a_name_the_owner_has_not_classed() -> None:
    public, private, _guards = _inputs(Wishes()) or ([], [], [])

    assert "accueil.example.org" not in public and "accueil.example.org" not in private


def test_the_script_manages_a_name_outside_the_catalogue_once_it_is_classed() -> None:
    kept = Wishes(
        public_by_design=frozenset({"host:accueil.example.org"}),
        internet=frozenset({"host:accueil.example.org"}),
    )
    closed = Wishes(public_by_design=frozenset({"host:accueil.example.org"}))

    assert "accueil.example.org" in (_inputs(kept) or ([], [], []))[0]
    assert "accueil.example.org" in (_inputs(closed) or ([], [], []))[1]


def test_the_script_never_closes_the_bare_name_of_a_zone() -> None:
    table = build_table(
        [
            Entry(
                id="service:home",
                kind=SERVICE,
                lowest=ANONYMOUS,
                name="Home",
                url="https://example.org",
            )
        ],
        {},
    )
    snapshot = parse_snapshot(
        "# aistack-collected-at: 2026-12-23T09:57:34+00:00\nrules: 2\nrule: app example.org -\nrule: status-404 - -\n"
    )
    entries = [row.entry for row in table.rows]
    _public, private, _guards = script_inputs(
        judge(entries, snapshot, Wishes()), snapshot, Wishes()
    ) or ([], [], [])

    assert private == []
