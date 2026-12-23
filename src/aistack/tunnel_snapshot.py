#!/usr/bin/env python3
"""
aistack-tunnel-snapshot — what the Cloudflare tunnel of this host lets in
(`ADR-0038` § 7, exposure page, X1).

One file, the Python standard library only. Installed as
`/usr/local/sbin/aistack-tunnel-snapshot`, run as root every ten minutes by
`aistack-tunnel-snapshot.timer`.

    aistack-tunnel-snapshot --output <dir> [--config /etc/cloudflared/config.yml]

It reads the `ingress:` rules of the tunnel configuration and writes
`<dir>/tunnel-ingress.txt` under a first line that dates it. For each rule,
in the order cloudflared applies them, one line:

    rule: <kind> <hostname> <path>

`kind` is `app` (the name is sent to a service), `status-403` or
`status-404` (cloudflared answers by itself, whatever the number is) or
`other` (a protocol this page does not judge). `hostname` and `path` are `-`
when the rule has none: the last rule, without a hostname, is the catch-all.
A wildcard stays a wildcard (`*.example.org`), a path rule is kept as the
regular expression it is.

The container that assesses the host cannot read `/etc/cloudflared`; this
reading is why the collector runs on the host and as root. It writes the
*kinds* of the answers and the names, never where a name is sent, never the
tunnel's identifier, never the credentials file: those lines of the
configuration are not read at all. Nothing is changed on the host.

A configuration that cannot be read, or that has no rule, removes the file
and fails the unit, so a reader never judges a stale answer as a current one.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

HEADER = "# aistack-collected-at:"
SNAPSHOT = "tunnel-ingress.txt"
DEFAULT_CONFIG = Path("/etc/cloudflared/config.yml")

_KEY = re.compile(r"^(?P<key>[A-Za-z][A-Za-z0-9_-]*):(?:\s+(?P<value>.*))?$")
_STATUS = re.compile(r"http_status:(\d{3})")
_APP_PREFIXES = ("http://", "https://", "unix:", "unix+tls:")
_READ = ("hostname", "path", "service")


class Rule(NamedTuple):
    """One ingress rule: the name it takes (empty for the catch-all), a path (empty for any) and what it does."""

    hostname: str
    path: str
    kind: str


def _scalar(raw: str) -> str:
    value = raw.strip()
    if value[:1] in ("'", '"'):
        end = value.find(value[0], 1)
        return value[1:] if end < 0 else value[1:end]
    if value.startswith("#"):
        return ""
    return value.split(" #", 1)[0].strip()


def kind_of(service: str) -> str:
    """What a rule does with a request: sends it to an application, answers a status, or something else."""

    text = service.strip().lower()
    status = _STATUS.fullmatch(text)
    if status is not None:
        return f"status-{status.group(1)}"
    if text.startswith(_APP_PREFIXES):
        return "app"
    return "other"


def _store(item: dict[str, str], text: str) -> None:
    match = _KEY.match(text)
    if match is not None and match.group("key") in _READ:
        item[match.group("key")] = _scalar(match.group("value") or "")


def parse_ingress(text: str) -> list[Rule] | None:
    """
    The rules of the top-level `ingress:` list, in order; `None` when the
    configuration has no such list. Read line by line, only the three keys
    of a rule (`hostname`, `path`, `service`): a nested block such as
    `originRequest`, the tunnel identifier and the credentials are skipped.
    """

    lines = text.splitlines()
    start = next((number for number, line in enumerate(lines) if re.match(r"^ingress:\s*(#.*)?$", line)), None)
    if start is None:
        return None

    items: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    dash: int | None = None
    key_column = 0

    for raw in lines[start + 1 :]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent == 0 and not stripped.startswith("-"):
            break  # the next top-level key: the list is over

        if stripped.startswith("-") and (stripped == "-" or stripped[1] == " "):
            if dash is None:
                dash = indent
            if indent == dash:
                current = {}
                items.append(current)
                body = stripped[1:].lstrip()
                key_column = indent + 1 + (len(stripped) - 1 - len(body))
                if body:
                    _store(current, body)
                continue

        if current is not None and indent == key_column:
            _store(current, stripped)

    return [
        Rule(item.get("hostname", "").lower(), item.get("path", ""), kind_of(item.get("service", "")))
        for item in items
        if item
    ]


def render(rules: list[Rule], source: Path) -> str:
    """The body of the snapshot (the dated first line is added when it is written)."""

    last = rules[-1] if rules else None
    catch_all = last.kind if last is not None and not last.hostname and not last.path else "missing"
    lines = [f"source: {source}", f"rules: {len(rules)}", f"catch-all: {catch_all}"]
    lines += [f"rule: {rule.kind} {rule.hostname or '-'} {rule.path or '-'}" for rule in rules]
    return "\n".join(lines) + "\n"


def _write(path: Path, text: str, owner: tuple[int, int]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        handle.write(text)
        temporary = Path(handle.name)
    os.chmod(temporary, 0o644)
    os.chown(temporary, *owner)
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write what the Cloudflare tunnel of this host lets in.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    arguments = parser.parse_args(argv)

    output: Path = arguments.output
    config: Path = arguments.config
    output.mkdir(parents=True, exist_ok=True)
    status = output.stat()
    owner = (status.st_uid, status.st_gid)
    target = output / SNAPSHOT

    try:
        text = config.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        target.unlink(missing_ok=True)
        print(f"tunnel: cannot read {config}: {error}", file=sys.stderr)
        return 1

    rules = parse_ingress(text)
    if not rules:
        target.unlink(missing_ok=True)
        print(f"tunnel: no ingress rule in {config}", file=sys.stderr)
        return 1

    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _write(target, f"{HEADER} {stamp}\n{render(rules, config)}", owner)
    return 0


if __name__ == "__main__":
    sys.exit(main())
