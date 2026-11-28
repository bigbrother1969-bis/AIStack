"""*Services Linux* inside AIStack's web application (LS3c,
`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`): a reading
screen, LAN only, over the Linux Services Runtime Catalog LS3a already
reads for its own anomalies."""

from __future__ import annotations

import json
from dataclasses import asdict
from html import unescape
from pathlib import Path

from fastapi.testclient import TestClient

from tests.unit.web_signed_in import signed_in

from aistack.catalog.linux_services import LinuxServicesCatalogBuilder
from aistack.i18n import Language, Languages
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from aistack.web.linux_services import CATALOG_FILE

PUBLIC_PORT = 8183
LAN_PORT = 8186
LISTENERS = Listeners(public_port=PUBLIC_PORT, lan_port=LAN_PORT)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))


def client(tmp_path: Path, port: int = LAN_PORT) -> TestClient:
    app = create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths())

    return signed_in(TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False))


def observation(*hosts: dict) -> dict:
    return {
        "provider": {"id": "aistack.provider.linux_services"},
        "collected_at": "2026-11-28T12:00:00+00:00",
        "linux_services": {"cidr": "192.168.1.0/24", "hosts": list(hosts)},
    }


def host(host: str, *services: dict, ssh_username: str = "pi") -> dict:
    return {"host": host, "ssh_username": ssh_username, "services": list(services)}


def service(
    name: str,
    *,
    unit_state: str = "active",
    listening_ports: list[int] | None = None,
    package_version: str | None = "1.0",
    config_path: str | None = "/etc/example.conf",
    observed_at: str = "2026-11-28T12:00:00+00:00",
) -> dict:
    entry: dict = {
        "service": name,
        "unit_state": unit_state,
        "listening_ports": listening_ports or [],
        "config_path": config_path,
        "observed_at": observed_at,
    }
    if package_version is not None:
        entry["package_version"] = package_version
    return entry


def write_catalog(tmp_path: Path, *hosts: dict) -> None:
    catalog = LinuxServicesCatalogBuilder().build(observation(*hosts))
    (tmp_path / CATALOG_FILE).write_text(json.dumps(asdict(catalog)), encoding="utf-8")


def test_without_a_catalog_the_page_says_to_run_a_scan(tmp_path: Path):
    reply = client(tmp_path).get("/linux-services/?lang=en")
    text = unescape(reply.text)

    assert reply.status_code == 200
    assert "No Linux services catalog yet" in text


def test_the_page_answers_with_and_without_the_trailing_slash(tmp_path: Path):
    assert client(tmp_path).get("/linux-services?lang=en").status_code == 200


def test_the_page_lists_services_by_host(tmp_path: Path):
    write_catalog(
        tmp_path,
        host("192.168.1.40", service("mariadb", unit_state="active", config_path="/etc/x.cnf")),
        host("192.168.1.41", service("apache", unit_state="failed", package_version=None, config_path=None)),
    )
    text = unescape(client(tmp_path).get("/linux-services/?lang=en").text)

    assert "192.168.1.40" in text and "192.168.1.41" in text
    assert "mariadb" in text and "apache" in text
    assert ">active<" in text
    assert ">failed<" in text


def test_a_service_with_no_version_or_config_shows_a_dash(tmp_path: Path):
    write_catalog(
        tmp_path,
        host("192.168.1.40", service("php", unit_state="active", package_version=None, config_path=None)),
    )
    text = unescape(client(tmp_path).get("/linux-services/?lang=en").text)

    assert "—" in text


def test_an_empty_catalog_says_nothing_was_found(tmp_path: Path):
    write_catalog(tmp_path)
    text = unescape(client(tmp_path).get("/linux-services/?lang=en").text)

    assert "found none of the four targeted services" in text


def test_a_corrupt_catalog_is_said_not_hidden(tmp_path: Path):
    (tmp_path / CATALOG_FILE).write_text("not valid json", encoding="utf-8")
    text = unescape(client(tmp_path).get("/linux-services/?lang=en").text)

    assert "not readable" in text


def test_the_page_is_in_french_too(tmp_path: Path):
    write_catalog(tmp_path, host("192.168.1.40", service("mariadb")))
    text = unescape(client(tmp_path).get("/linux-services/?lang=fr").text)

    assert "Services Linux" in text
    assert "actif" in text


def test_the_page_is_not_served_on_the_public_port(tmp_path: Path):
    assert client(tmp_path, PUBLIC_PORT).get("/linux-services/").status_code == 404


def test_the_page_asks_for_a_signed_in_person(tmp_path: Path):
    app = create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths())
    reply = TestClient(app, base_url=f"http://testserver:{LAN_PORT}", follow_redirects=False).get("/linux-services/")

    assert reply.status_code in (302, 303, 307, 401)
