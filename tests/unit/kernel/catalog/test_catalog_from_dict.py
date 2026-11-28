"""
`aistack.kernel.catalog.catalog_from_dict` — the inverse of
`dataclasses.asdict(catalog)`, which every `*CatalogArtifactGenerator`
writes to disk (LS3b,
`CADRAGE-2026-11-28-ls3-affichage-qualification-ecart.md`): the only
way a consumer that does not live-collect reads a Runtime Catalog back.
"""

from __future__ import annotations

from dataclasses import asdict

from aistack.kernel.catalog import Catalog, CatalogItem, catalog_from_dict


def test_a_catalog_round_trips_through_its_own_dict():
    catalog = Catalog(
        catalog_id="linux-services-runtime",
        title="Linux Services Runtime Catalog",
        items=(
            CatalogItem(
                id="192.168.1.40/mariadb",
                label="mariadb (192.168.1.40)",
                kind="linux_service",
                source="192.168.1.40",
                metadata={"host": "192.168.1.40", "service": "mariadb", "unit_state": "failed"},
            ),
        ),
        metadata={"cidr": "192.168.1.0/24"},
    )

    assert catalog_from_dict(asdict(catalog)) == catalog


def test_a_catalog_with_no_items_round_trips():
    catalog = Catalog(catalog_id="empty", title="Empty", items=())

    assert catalog_from_dict(asdict(catalog)) == catalog


def test_a_missing_metadata_key_defaults_to_empty():
    data = {
        "catalog_id": "x",
        "title": "X",
        "items": [{"id": "a", "label": "A", "kind": "", "source": "", "metadata": {}}],
    }

    catalog = catalog_from_dict(data)

    assert catalog.metadata == {}
    assert catalog.items[0].metadata == {}
