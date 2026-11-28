from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class CatalogItem:
    id: str
    label: str
    kind: str = ""
    source: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Catalog:
    catalog_id: str
    title: str
    items: tuple[CatalogItem, ...]
    metadata: dict[str, str] = field(default_factory=dict)


def catalog_from_dict(data: Mapping[str, Any]) -> Catalog:
    """
    The inverse of `dataclasses.asdict(catalog)` — reconstructs a
    `Catalog` from the JSON a `*CatalogArtifactGenerator` wrote (LS3b,
    `CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`): the
    only way a consumer that does not live-collect (an SSH scan is too
    costly to repeat on every cockpit read) can read a Runtime Catalog
    back.
    """

    return Catalog(
        catalog_id=data["catalog_id"],
        title=data["title"],
        items=tuple(CatalogItem(**item) for item in data["items"]),
        metadata=dict(data.get("metadata", {})),
    )
