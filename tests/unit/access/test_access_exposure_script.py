"""The script that makes the tunnel say what is wanted (`ADR-0038` § 7, X4): checked on a made-up configuration."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from aistack.access.exposure_script import CORE, build_script, valid_host

CONFIG = """\
tunnel: abc
credentials-file: /etc/cloudflared/abc.json

ingress:
  - hostname: jellyfin.example.org
    service: http://localhost:80
  - hostname: vault.example.org
    path: ^/admin
    service: http_status:403
  - hostname: vault.example.org
    service: http://localhost:80
  - hostname: radarr.example.org
    service: http://localhost:80
    originRequest:
      noTLSVerify: true
  - hostname: gitea.example.org
    service: http_status:403   # aistack-etait: http://localhost:8101
  - hostname: seerr.example.org
    service: http_status:403
  - hostname: example.org
    service: http://localhost:8100
  - hostname: '*.example.net'
    service: http://localhost:80
  - service: http_status:404
"""


def run(tmp_path: Path, public: str, private: str, guards: str = "") -> tuple[str, str]:
    config = tmp_path / "config.yml"
    config.write_text(CONFIG, encoding="utf-8")
    out = tmp_path / "new.yml"
    done = subprocess.run(
        [
            sys.executable,
            "-I",
            "-",
            str(config),
            str(out),
            public,
            private,
            guards,
            "http://localhost:80",
        ],
        input=CORE,
        text=True,
        capture_output=True,
        check=True,
    )

    return out.read_text(encoding="utf-8"), done.stdout


def test_a_name_wanted_public_gets_its_destination_back(tmp_path: Path) -> None:
    new, report = run(tmp_path, "gitea.example.org seerr.example.org", "")

    assert (
        "service: http://localhost:8101\n" in new
    )  # remembered by the script that closed it
    assert "  - hostname: seerr.example.org\n    service: http://localhost:80\n" in new
    assert "gitea.example.org -> http://localhost:8101" in report
    assert (
        "seerr.example.org -> http://localhost:80  (destination par défaut)" in report
    )
    assert "aistack-etait" not in new.split("gitea.example.org")[1].split("hostname")[0]


def test_a_name_not_wanted_answers_403_and_remembers_where_it_went(
    tmp_path: Path,
) -> None:
    new, _report = run(tmp_path, "", "radarr.example.org")

    assert (
        "    service: http_status:403   # aistack-etait: http://localhost:80\n    originRequest:"
        in new
    )


def test_what_the_script_closes_it_can_open_again(tmp_path: Path) -> None:
    closed, _ = run(tmp_path, "", "radarr.example.org")
    config = tmp_path / "config.yml"
    config.write_text(closed, encoding="utf-8")
    out = tmp_path / "again.yml"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-",
            str(config),
            str(out),
            "radarr.example.org",
            "",
            "",
            "http://localhost:9",
        ],
        input=CORE,
        text=True,
        capture_output=True,
        check=True,
    )

    assert out.read_text(encoding="utf-8") == CONFIG


def test_path_rules_wildcards_and_unnamed_names_are_left_alone(tmp_path: Path) -> None:
    new, _report = run(tmp_path, "jellyfin.example.org", "radarr.example.org")

    assert (
        "  - hostname: vault.example.org\n    path: ^/admin\n    service: http_status:403\n"
        in new
    )
    assert "  - hostname: '*.example.net'\n    service: http://localhost:80\n" in new
    assert "  - hostname: example.org\n    service: http://localhost:8100\n" in new
    assert new.endswith("  - service: http_status:404\n")


def test_a_declared_administration_path_gets_its_rule_when_it_has_none(
    tmp_path: Path,
) -> None:
    new, report = run(
        tmp_path,
        "jellyfin.example.org vault.example.org",
        "",
        "jellyfin.example.org|^/admin vault.example.org|^/admin",
    )

    assert (
        "  - hostname: jellyfin.example.org\n    path: '^/admin'\n    service: http_status:403\n  - hostname: jellyfin"
        in new
    )
    assert new.count("path: ^/admin") == 1  # vault already had its own
    assert "jellyfin.example.org ^/admin" in report


def test_a_wanted_name_with_no_rule_gets_one_before_the_catch_all(
    tmp_path: Path,
) -> None:
    new, _report = run(tmp_path, "nouveau.example.org", "")

    assert new.endswith(
        "  - hostname: nouveau.example.org\n    service: http://localhost:80\n  - service: http_status:404\n"
    )


def test_nothing_to_do_changes_nothing(tmp_path: Path) -> None:
    new, _report = run(
        tmp_path, "jellyfin.example.org", "gitea.example.org seerr.example.org"
    )

    assert new == CONFIG


def test_the_generated_script_is_valid_bash_with_the_names_in_it(
    tmp_path: Path,
) -> None:
    text = build_script(
        ["b.example.org", "a.example.org"],
        ["a.example.org", "c.example.org"],
        [("a.example.org", "/admin")],
        "now",
    )
    path = tmp_path / "script.sh"
    path.write_text(text, encoding="utf-8")

    assert subprocess.run(["bash", "-n", str(path)]).returncode == 0
    assert 'PUBLIC="a.example.org b.example.org"' in text
    assert (
        'PRIVATE="c.example.org"' in text
    )  # a name both public and private stays public
    assert 'GUARDS="a.example.org|^/admin"' in text
    assert (
        "EXPOSER" in text and "avant-exposition" in text and "ingress validate" in text
    )


@pytest.mark.parametrize(
    "bad",
    [
        "a b.example.org",
        "x;rm.example.org",
        "$(id).example.org",
        "192.168.1.10",
        "localhost",
        "",
    ],
)
def test_a_name_that_is_not_a_tunnel_name_is_refused(bad: str) -> None:
    assert not valid_host(bad)

    with pytest.raises(ValueError):
        build_script([bad], [], [], "now")


def test_a_path_that_could_break_the_script_is_refused() -> None:
    with pytest.raises(ValueError):
        build_script(["a.example.org"], [], [("a.example.org", "/a'; rm -rf /")], "now")
