"""
What the Cloudflare tunnel lets in, set against what the owner wants (`ADR-0038`, exposure page, X2).

Three things, all pure functions over values already read:

- the **snapshot** the host collector writes (`aistack.tunnel_snapshot`): the rules of the
  tunnel in the order cloudflared applies them, each with what it does (`app`, `status-NNN`,
  `other`), the name it takes and an optional path. The first rule that matches a request
  answers it; the last one, without a name, is the catch-all;
- the **measure** of a name: reached by an application (`internet`), refused by a rule that
  names it (`private`), named by no rule so that the catch-all answers (`absent`), outside the
  tunnel (an address, a name without a dot), or not judged. A snapshot that is missing or old
  measures nothing: nothing is ever judged healthy on a stale answer;
- the **wishes** of the owner (`exposure_owner.yml`, read in `exposure_files`): the services he
  wants on the Internet, the ones protected by an account of their own, and the ones public by design
  (a website meant for everyone). A service in neither class is treated as having no protection, and
  what has none is never put on the Internet: the ceiling is the code's, the owner's file can only ask
  for less.

A name the tunnel knows and no service of the house carries (the home page, a site served by
another stack) can be classed too, as a `host:<name>` pseudo-service. Such a name is *managed* only once
the owner has classed or asked for it: until then it is shown, never judged and never touched by the script.

`judge` sets the measure against the wish for every service and names the gaps. It decides
nothing and writes nothing.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from urllib.parse import urlsplit

from aistack.access.model import ANONYMOUS, SERVICE, Entry

HEADER = "# aistack-collected-at:"
# The collector runs every ten minutes: three missed passes and the snapshot no longer says what the tunnel does.
MAX_AGE = timedelta(minutes=30)
# A clock that is a little ahead of the host's is not a reason to refuse the snapshot.
SKEW = timedelta(minutes=2)


class Measure(StrEnum):
    INTERNET = "internet"
    PRIVATE = "private"
    ABSENT = "absent"
    OFF_TUNNEL = "off-tunnel"
    OTHER = "other"
    NOT_MEASURED = "not-measured"


HOST_PREFIX = "host:"
PROTECTION_OWN = "own"
PROTECTION_DESIGN = "design"
PROTECTION_NONE = "none"


class Gap(StrEnum):
    EXPOSED = "exposed"  # on the Internet, and not wanted there
    NOT_OPEN = "not-open"  # wanted on the Internet, and refused or not routed
    NOT_ALLOWED = (
        "not-allowed"  # wanted on the Internet, but no protection: the ceiling refuses
    )
    ADMIN_OPEN = "admin-open"  # an administration path answers from the Internet


@dataclass(frozen=True)
class Rule:
    """One rule of the tunnel. `hostname` is empty for the catch-all, `path` for a rule that takes any path."""

    kind: str
    hostname: str
    path: str


@dataclass(frozen=True)
class Snapshot:
    collected_at: datetime
    rules: tuple[Rule, ...]

    def fresh(self, now: datetime, max_age: timedelta = MAX_AGE) -> bool:
        age = now - self.collected_at
        return -SKEW <= age <= max_age


def parse_snapshot(text: str) -> Snapshot:
    """
    The snapshot in `text`. A first line without the date, a date without a zone, no rule, or a count
    that is not the number of rules (a file cut short) is a `ValueError`; a line it does not know is ignored.
    """

    lines = text.splitlines()

    if not lines or not lines[0].startswith(HEADER):
        raise ValueError("tunnel snapshot: the first line does not date it")

    try:
        collected_at = datetime.fromisoformat(lines[0][len(HEADER) :].strip())
    except ValueError as error:
        raise ValueError("tunnel snapshot: the date is not readable") from error

    if collected_at.tzinfo is None:
        raise ValueError("tunnel snapshot: the date has no time zone")

    rules: list[Rule] = []
    declared: int | None = None

    for line in lines[1:]:
        if line.startswith("rules: "):
            try:
                declared = int(line[len("rules: ") :])
            except ValueError as error:
                raise ValueError(
                    "tunnel snapshot: the number of rules is not a number"
                ) from error
        elif line.startswith("rule: "):
            parts = line[len("rule: ") :].split(" ", 2)

            if len(parts) != 3 or not parts[0]:
                raise ValueError(f"tunnel snapshot: a rule is not readable: {line!r}")

            kind, hostname, path = parts
            rules.append(
                Rule(
                    kind,
                    "" if hostname == "-" else hostname.lower(),
                    "" if path == "-" else path,
                )
            )

    if not rules:
        raise ValueError("tunnel snapshot: no rule")

    if declared is not None and declared != len(rules):
        raise ValueError(
            f"tunnel snapshot: {declared} rules declared, {len(rules)} found"
        )

    return Snapshot(collected_at, tuple(rules))


def host_of(url: str) -> str | None:
    """The host name of an address, in lower case; `None` when there is none."""

    text = url.strip()

    if not text:
        return None

    host = urlsplit(text if "://" in text else "//" + text).hostname

    return host or None


def is_name(host: str) -> bool:
    """Whether `host` is a name the tunnel can route: not an address, and with at least one dot."""

    try:
        ipaddress.ip_address(host)
    except ValueError:
        return "." in host

    return False


def _host_matches(pattern: str, host: str) -> bool:
    if not pattern:
        return True

    if "*" not in pattern:
        return pattern == host

    expression = ".*".join(re.escape(part) for part in pattern.split("*"))

    return re.fullmatch(expression, host) is not None


def _path_matches(pattern: str, path: str) -> bool:
    if not pattern:
        return True

    try:
        return re.search(pattern, path) is not None
    except re.error:
        return False  # cloudflared would refuse such a rule: it answers nothing


def measure_host(
    snapshot: Snapshot | None, host: str | None, path: str = "/"
) -> Measure:
    """What the tunnel does with a request for `path` on `host`: the first rule that matches answers."""

    if snapshot is None:
        return Measure.NOT_MEASURED

    if host is None or not is_name(host):
        return Measure.OFF_TUNNEL

    for rule in snapshot.rules:
        if not (
            _host_matches(rule.hostname, host.lower())
            and _path_matches(rule.path, path)
        ):
            continue

        if rule.kind == "app":
            return Measure.INTERNET

        if rule.kind.startswith("status-"):
            return Measure.PRIVATE if rule.hostname else Measure.ABSENT

        return Measure.OTHER

    return Measure.ABSENT


@dataclass(frozen=True)
class Wishes:
    """
    What the owner asked for. `internet`: the services he wants reached from the Internet (all the others stay
    private). `own_account`: the services protected by an account of their own. `public_by_design`: the services
    that are meant for everyone (a public website). The ceiling lets onto the Internet only those two classes.
    `admin_paths`: for a service, the paths that must answer nobody from the Internet.
    """

    internet: frozenset[str] = frozenset()
    own_account: frozenset[str] = frozenset()
    public_by_design: frozenset[str] = frozenset()
    admin_paths: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def protection(self, entry_id: str) -> str:
        """`own`, `design` or `none`. A service listed in both classes counts as having an account of its own."""

        if entry_id in self.own_account:
            return PROTECTION_OWN

        return (
            PROTECTION_DESIGN if entry_id in self.public_by_design else PROTECTION_NONE
        )

    def may_open(self, entry_id: str) -> bool:
        """The ceiling: a service with no protection is never put on the Internet."""

        return self.protection(entry_id) != PROTECTION_NONE

    def asked(self, entry_id: str) -> bool:
        return entry_id in self.internet

    def managed(self, entry_id: str) -> bool:
        """Classed or asked for by the owner: what the page judges and the script may change."""

        return self.protection(entry_id) != PROTECTION_NONE or self.asked(entry_id)

    def wanted(self, entry_id: str) -> bool:
        """Asked for, and allowed: what the owner's file comes to once the ceiling is applied."""

        return self.asked(entry_id) and self.may_open(entry_id)


@dataclass(frozen=True)
class Exposure:
    """One service: where it is reached, what was measured, what is wanted and what differs."""

    entry: Entry
    host: str | None
    measure: Measure
    asked: bool
    wanted: bool
    protection: str
    gaps: tuple[Gap, ...]

    @property
    def judged(self) -> bool:
        return self.measure is not Measure.NOT_MEASURED


def _gaps(
    entry_id: str,
    host: str | None,
    measure: Measure,
    snapshot: Snapshot | None,
    wishes: Wishes,
) -> tuple[Gap, ...]:
    found: list[Gap] = []
    asked, wanted = wishes.asked(entry_id), wishes.wanted(entry_id)

    if asked and not wanted:
        found.append(Gap.NOT_ALLOWED)

    if measure is Measure.INTERNET and not wanted:
        found.append(Gap.EXPOSED)

    if wanted and measure in (Measure.PRIVATE, Measure.ABSENT):
        found.append(Gap.NOT_OPEN)

    if measure is Measure.INTERNET:
        for path in wishes.admin_paths.get(entry_id, ()):
            if measure_host(snapshot, host, path) is Measure.INTERNET:
                found.append(Gap.ADMIN_OPEN)
                break

    return tuple(found)


def host_entry(name: str) -> Entry:
    """A name of the tunnel that no service carries, as a pseudo-service the owner can class."""

    return Entry(
        id=f"{HOST_PREFIX}{name}",
        kind=SERVICE,
        lowest=ANONYMOUS,
        name=name,
        url=f"https://{name}",
    )


def outside_entries(entries: Iterable[Entry], snapshot: Snapshot | None) -> list[Entry]:
    """
    The names the tunnel routes that none of `entries` carries, in the order of the rules. Wildcards and path rules
    are not names the owner can class: a wildcard answers many names, and a path rule is a part of one.
    """

    if snapshot is None:
        return []

    taken = {host for host in (host_of(entry.url) for entry in entries) if host}
    names: list[str] = []

    for rule in snapshot.rules:
        host = rule.hostname

        if (
            not host
            or rule.path
            or "*" in host
            or host in taken
            or host in names
            or not is_name(host)
        ):
            continue

        names.append(host)

    return [host_entry(name) for name in names]


def wildcards(snapshot: Snapshot | None) -> list[str]:
    """The wildcard names of the tunnel, shown but never classed or changed by the script."""

    if snapshot is None:
        return []

    found: list[str] = []

    for rule in snapshot.rules:
        if (
            rule.hostname
            and "*" in rule.hostname
            and not rule.path
            and rule.hostname not in found
        ):
            found.append(rule.hostname)

    return found


def judge(
    entries: Iterable[Entry], snapshot: Snapshot | None, wishes: Wishes
) -> tuple[Exposure, ...]:
    """
    The exposure of every service among `entries` (screens are not reached through the tunnel), in order.
    A `host:` pseudo-service the owner has neither classed nor asked for is measured, never judged.
    """

    rows: list[Exposure] = []

    for entry in entries:
        if entry.kind != SERVICE:
            continue

        host = host_of(entry.url)
        measure = measure_host(snapshot, host)
        unmanaged = entry.id.startswith(HOST_PREFIX) and not wishes.managed(entry.id)
        rows.append(
            Exposure(
                entry=entry,
                host=host,
                measure=measure,
                asked=wishes.asked(entry.id),
                wanted=wishes.wanted(entry.id),
                protection=wishes.protection(entry.id),
                gaps=()
                if unmanaged
                else _gaps(entry.id, host, measure, snapshot, wishes),
            )
        )

    return tuple(rows)


def find_gaps(rows: Iterable[Exposure]) -> tuple[Exposure, ...]:
    """The services whose measure differs from what is wanted, or that the ceiling refuses."""

    return tuple(row for row in rows if row.gaps)
