"""
The tunnel snapshot (`ADR-0038` § 7, X1): what the Cloudflare configuration of the host lets in, written for the
container that cannot read it.
"""

from __future__ import annotations

import ast
import os
import stat
import sys
from pathlib import Path

import pytest

from aistack import tunnel_snapshot
from aistack.tunnel_snapshot import HEADER, SNAPSHOT, Rule, kind_of, main, parse_ingress, render

TUNNEL = """\
tunnel: 11111111-2222-3333-4444-555555555555
credentials-file: /etc/cloudflared/11111111-2222-3333-4444-555555555555.json

ingress:
  - hostname: jellyfin.example.org
    service: http://localhost:80
  - hostname: "VAULT.example.org"   # the vault
    path: ^/admin
    service: http_status:403
  - hostname: vault.example.org
    service: http://localhost:80
    originRequest:
      noTLSVerify: true
      httpHostHeader: secret.internal
  - hostname: '*.example.net'
    service: http://localhost:80
  - hostname: gitea.example.org
    service: 'http_status:403'
  - hostname: ssh.example.org
    service: ssh://localhost:22
  - service: http_status:404
"""


def snapshot(tmp_path: Path, config: str | None = TUNNEL) -> Path:
    source = tmp_path / "config.yml"
    if config is not None:
        source.write_text(config, encoding="utf-8")
    return source


def test_the_rules_come_in_the_order_cloudflared_applies_them():
    rules = parse_ingress(TUNNEL)

    assert rules == [
        Rule("jellyfin.example.org", "", "app"),
        Rule("vault.example.org", "^/admin", "status-403"),
        Rule("vault.example.org", "", "app"),
        Rule("*.example.net", "", "app"),
        Rule("gitea.example.org", "", "status-403"),
        Rule("ssh.example.org", "", "other"),
        Rule("", "", "status-404"),
    ]


@pytest.mark.parametrize(
    ("service", "kind"),
    [
        ("http://localhost:80", "app"),
        ("https://nginx:443", "app"),
        ("unix:/run/app.sock", "app"),
        ("http_status:403", "status-403"),
        ("HTTP_STATUS:404", "status-404"),
        ("http_status:503", "status-503"),
        ("ssh://localhost:22", "other"),
        ("hello_world", "other"),
        ("", "other"),
    ],
)
def test_what_a_rule_does_is_one_of_four_kinds(service: str, kind: str):
    assert kind_of(service) == kind


def test_a_list_at_the_same_indent_as_its_key_and_keys_in_any_order_are_read():
    text = "ingress:\n- service: http://localhost:80\n  hostname: a.example.org\n"
    text += "- service: http_status:404\nmetrics: x:1\n"

    rules = parse_ingress(text)

    assert rules == [Rule("a.example.org", "", "app"), Rule("", "", "status-404")]


def test_what_comes_after_the_list_is_not_read():
    rules = parse_ingress("ingress:\n  - service: http_status:404\nwarp-routing:\n  enabled: true\n  hostname: x\n")

    assert rules == [Rule("", "", "status-404")]


def test_a_configuration_without_a_list_has_no_rules_and_an_empty_list_has_none_either():
    assert parse_ingress("tunnel: abc\n") is None
    assert parse_ingress("ingress:\n") == []


def test_the_snapshot_says_the_names_and_the_kinds_and_nothing_of_the_rest():
    text = render(parse_ingress(TUNNEL) or [], Path("/etc/cloudflared/config.yml"))

    assert "rule: app jellyfin.example.org -\n" in text
    assert "rule: status-403 vault.example.org ^/admin\n" in text
    assert "rule: app *.example.net -\n" in text
    assert "rule: status-404 - -\n" in text
    assert "rules: 7\ncatch-all: status-404\n" in text
    for secret in ("11111111", "credentials", "localhost", "secret.internal", "noTLSVerify", "22"):
        assert secret not in text.replace("rules: 7", "").replace("/etc/cloudflared/config.yml", "")


def test_a_configuration_whose_last_rule_has_a_name_has_no_catch_all():
    text = render([Rule("a.example.org", "", "app")], Path("c.yml"))

    assert "catch-all: missing" in text


def test_it_writes_the_dated_file_for_the_owner_of_the_folder(tmp_path: Path):
    output = tmp_path / "security-host"

    assert main(["--output", str(output), "--config", str(snapshot(tmp_path))]) == 0

    written = output / SNAPSHOT
    lines = written.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith(HEADER)
    assert "rule: app jellyfin.example.org -" in lines
    assert stat.S_IMODE(written.stat().st_mode) == 0o644
    assert written.stat().st_uid == output.stat().st_uid
    assert sorted(path.name for path in output.iterdir()) == [SNAPSHOT]


@pytest.mark.parametrize("config", [None, "tunnel: abc\n", "ingress:\n"])
def test_a_configuration_that_says_nothing_removes_the_old_file_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], config: str | None
):
    output = tmp_path / "out"
    output.mkdir()
    (output / SNAPSHOT).write_text("old\n", encoding="utf-8")

    assert main(["--output", str(output), "--config", str(snapshot(tmp_path, config))]) == 1

    assert not (output / SNAPSHOT).exists()
    assert "tunnel:" in capsys.readouterr().err


def test_a_second_run_replaces_the_file_whole(tmp_path: Path):
    output = tmp_path / "out"
    config = snapshot(tmp_path)
    main(["--output", str(output), "--config", str(config)])
    config.write_text("ingress:\n  - service: http_status:404\n", encoding="utf-8")

    main(["--output", str(output), "--config", str(config)])

    body = (output / SNAPSHOT).read_text(encoding="utf-8")
    assert "jellyfin" not in body and "rules: 1" in body


def test_the_collector_is_one_file_of_the_standard_library():
    """It is copied alone to `/usr/local/sbin` of a host that has no AIStack: it may import nothing else."""

    tree = ast.parse(Path(tunnel_snapshot.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])

    assert imported <= set(sys.stdlib_module_names)
    assert os.access(tunnel_snapshot.__file__, os.R_OK)
