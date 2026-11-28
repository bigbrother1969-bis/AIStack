from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from aistack.contracts.linux_service_declaration import LinuxServiceDeclaration

_REQUIRED_SERVICE_FIELDS = ("name", "host")


def load_linux_services_inventory_yaml(path: Path) -> tuple[LinuxServiceDeclaration, ...]:
    """
    Load the `LS3d` declared Linux services inventory from YAML: each
    service the owner expects, and the host it is declared on.

    The file is edited by hand; a missing required key raises a
    `ValueError` naming it.
    """

    with path.open("r", encoding="utf-8") as stream:
        try:
            data = yaml.safe_load(stream)
        except yaml.YAMLError as error:
            raise ValueError(
                f"Linux services inventory {path} is not valid YAML: {error}"
            ) from error

    if not isinstance(data, dict):
        raise ValueError(f"Linux services inventory must contain a mapping: {path}")

    if "services" not in data:
        raise ValueError(f"Linux services inventory {path} is missing: services")

    services_data = data["services"]

    if not isinstance(services_data, list):
        raise ValueError(f"Linux services inventory {path}: services must be a list")

    return tuple(
        _load_service(item, path, index) for index, item in enumerate(services_data)
    )


def _load_service(
    data: Any, path: Path, index: int
) -> LinuxServiceDeclaration:
    label = f"Linux services inventory {path}: services[{index}]"

    if not isinstance(data, dict):
        raise ValueError(f"{label} must be a mapping")

    _require(data, _REQUIRED_SERVICE_FIELDS, label)

    return LinuxServiceDeclaration(
        service=data["name"],
        host=data["host"],
        on_demand=_on_demand(data.get("on_demand", False), label),
    )


def _on_demand(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label}: on_demand must be true or false")
    return value


def _require(data: dict, fields: tuple[str, ...], label: str) -> None:
    missing = [field for field in fields if field not in data]

    if missing:
        raise ValueError(f"{label} is missing: {', '.join(missing)}")
