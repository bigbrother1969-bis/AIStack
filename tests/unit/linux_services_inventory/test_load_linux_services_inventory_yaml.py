from pathlib import Path

import pytest

from aistack.linux_services_inventory.yaml import load_linux_services_inventory_yaml


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_complete_definition_is_loaded(tmp_path: Path):
    path = write(
        tmp_path / "linux_services_inventory.yml",
        """
        services:
          - name: mariadb
            host: 192.168.1.40
          - name: postgresql
            host: 192.168.1.41
            on_demand: true
        """,
    )

    declarations = load_linux_services_inventory_yaml(path)

    assert len(declarations) == 2

    by_service = {(d.service, d.host): d for d in declarations}
    assert by_service[("mariadb", "192.168.1.40")].on_demand is False
    assert by_service[("postgresql", "192.168.1.41")].on_demand is True


def test_an_empty_definition_loads_as_no_declarations(tmp_path: Path):
    path = write(tmp_path / "linux_services_inventory.yml", "services: []\n")

    assert load_linux_services_inventory_yaml(path) == ()


def test_a_definition_missing_services_is_refused(tmp_path: Path):
    path = write(tmp_path / "bad.yml", "not_services: []\n")

    with pytest.raises(ValueError, match="missing: services"):
        load_linux_services_inventory_yaml(path)


def test_services_that_is_not_a_list_is_refused(tmp_path: Path):
    path = write(tmp_path / "bad.yml", "services: not-a-list\n")

    with pytest.raises(ValueError, match="must be a list"):
        load_linux_services_inventory_yaml(path)


def test_a_service_entry_that_is_not_a_mapping_is_refused(tmp_path: Path):
    path = write(tmp_path / "bad.yml", "services:\n  - just-a-string\n")

    with pytest.raises(ValueError, match="must be a mapping"):
        load_linux_services_inventory_yaml(path)


def test_a_service_entry_missing_name_is_refused(tmp_path: Path):
    path = write(tmp_path / "bad.yml", "services:\n  - host: 192.168.1.40\n")

    with pytest.raises(ValueError, match="missing: name"):
        load_linux_services_inventory_yaml(path)


def test_a_service_entry_missing_host_is_refused(tmp_path: Path):
    path = write(tmp_path / "bad.yml", "services:\n  - name: mariadb\n")

    with pytest.raises(ValueError, match="missing: host"):
        load_linux_services_inventory_yaml(path)


def test_an_on_demand_that_is_not_a_boolean_is_refused(tmp_path: Path):
    path = write(
        tmp_path / "bad.yml",
        "services:\n  - name: mariadb\n    host: 192.168.1.40\n    on_demand: yes-please\n",
    )

    with pytest.raises(ValueError, match="on_demand must be true or false"):
        load_linux_services_inventory_yaml(path)


def test_a_definition_that_is_not_a_mapping_is_refused(tmp_path: Path):
    path = write(tmp_path / "list.yml", "- one\n- two\n")

    with pytest.raises(ValueError, match="mapping"):
        load_linux_services_inventory_yaml(path)


def test_invalid_yaml_syntax_is_reported_as_a_value_error(tmp_path: Path):
    path = write(tmp_path / "broken.yml", "services: [not, valid,\n")

    with pytest.raises(ValueError, match="not valid YAML"):
        load_linux_services_inventory_yaml(path)


def test_the_shipped_default_declares_nothing():
    """
    `src/aistack/linux_services_inventory/definitions/linux_services_inventory.yml`
    ships empty, the same convention `service_categorization.yml` and
    `backup_strategy.yml` follow — nothing is declared on a new
    installation. Loading it here catches a typo in the real,
    hand-written file, the same discipline the other declared
    definitions already hold for their own shipped default.
    """

    repo_root = Path(__file__).resolve().parents[3]

    declarations = load_linux_services_inventory_yaml(
        repo_root
        / "src"
        / "aistack"
        / "linux_services_inventory"
        / "definitions"
        / "linux_services_inventory.yml"
    )

    assert declarations == ()
