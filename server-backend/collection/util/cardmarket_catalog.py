"""Cardmarket Magic singles product catalog (names, expansions, metacards).

The daily price guide only has idProduct + prices. The product list adds
idMetacard / idExpansion so foil-only treatments (e.g. Star Trek surge foil)
can be linked to the same card's nonfoil product without guessing nearby IDs.
"""

from __future__ import annotations

import json
import logging
import pickle
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from lib.config import DATA_DIR, HTTP_USER_AGENT
from lib.run_log import get_logger
from util.http_client import http_get

log = get_logger(__name__)

PRODUCT_LIST_URL = (
    "https://downloads.s3.cardmarket.com/productCatalog/productList/products_singles_1.json"
)
PRODUCT_LIST_CACHE = DATA_DIR / "cardmarket_products_singles.json"
PRODUCT_LIST_INDEX_CACHE = DATA_DIR / "cardmarket_products_singles.pkl"
# Catalog changes when Cardmarket adds releases; refresh weekly unless forced.
PRODUCT_LIST_MAX_AGE = timedelta(days=7)
REQUEST_HEADERS = {"User-Agent": HTTP_USER_AGENT}

_CATALOG_MEMORY: "ProductCatalogIndex | None" = None
_CATALOG_CACHE_LOGGED = False


@dataclass(frozen=True)
class CatalogProduct:
    id_product: int
    name: str
    id_expansion: int
    id_metacard: int


@dataclass
class ProductCatalogIndex:
    by_id: dict[int, CatalogProduct]
    by_metacard: dict[int, tuple[CatalogProduct, ...]]
    foil_only_expansions: frozenset[int]


def invalidate_product_catalog_memory_cache() -> None:
    global _CATALOG_MEMORY, _CATALOG_CACHE_LOGGED
    _CATALOG_MEMORY = None
    _CATALOG_CACHE_LOGGED = False


def _invalidate_product_index_cache() -> None:
    invalidate_product_catalog_memory_cache()
    try:
        PRODUCT_LIST_INDEX_CACHE.unlink(missing_ok=True)
    except OSError:
        pass


def product_list_cache_is_fresh(mtime: float, *, now: datetime | None = None) -> bool:
    current = now or datetime.now().astimezone()
    cached_at = datetime.fromtimestamp(mtime).astimezone()
    return current - cached_at < PRODUCT_LIST_MAX_AGE


def ensure_product_list(force: bool = False, logger: logging.Logger | None = None) -> Path:
    global _CATALOG_CACHE_LOGGED
    request_log = logger or log
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not force and PRODUCT_LIST_CACHE.is_file():
        if product_list_cache_is_fresh(PRODUCT_LIST_CACHE.stat().st_mtime):
            if not _CATALOG_CACHE_LOGGED:
                request_log.info("Using cached Cardmarket product list: %s", PRODUCT_LIST_CACHE)
                _CATALOG_CACHE_LOGGED = True
            return PRODUCT_LIST_CACHE

    if force:
        request_log.info("Forcing Cardmarket product list download")
    else:
        request_log.info("Downloading Cardmarket product list")
    response = http_get(
        PRODUCT_LIST_URL,
        headers=REQUEST_HEADERS,
        timeout=180,
        logger=request_log,
        label="Cardmarket product list",
    )
    response.raise_for_status()
    PRODUCT_LIST_CACHE.write_bytes(response.content)
    _invalidate_product_index_cache()
    request_log.info("Saved Cardmarket product list to %s", PRODUCT_LIST_CACHE)
    return PRODUCT_LIST_CACHE


def _build_index(products: list[dict]) -> ProductCatalogIndex:
    by_id: dict[int, CatalogProduct] = {}
    by_metacard_lists: dict[int, list[CatalogProduct]] = {}
    for raw in products:
        try:
            product_id = int(raw["idProduct"])
            metacard = int(raw["idMetacard"])
            expansion = int(raw["idExpansion"])
        except (KeyError, TypeError, ValueError):
            continue
        item = CatalogProduct(
            id_product=product_id,
            name=str(raw.get("name") or ""),
            id_expansion=expansion,
            id_metacard=metacard,
        )
        by_id[product_id] = item
        by_metacard_lists.setdefault(metacard, []).append(item)
    by_metacard = {
        metacard: tuple(sorted(items, key=lambda item: item.id_product))
        for metacard, items in by_metacard_lists.items()
    }
    return ProductCatalogIndex(
        by_id=by_id,
        by_metacard=by_metacard,
        foil_only_expansions=frozenset(),
    )


def _load_index_cache() -> ProductCatalogIndex | None:
    if not PRODUCT_LIST_INDEX_CACHE.is_file() or not PRODUCT_LIST_CACHE.is_file():
        return None
    try:
        if PRODUCT_LIST_INDEX_CACHE.stat().st_mtime < PRODUCT_LIST_CACHE.stat().st_mtime:
            return None
        with PRODUCT_LIST_INDEX_CACHE.open("rb") as handle:
            payload = pickle.load(handle)
        if isinstance(payload, ProductCatalogIndex):
            return payload
    except Exception:
        return None
    return None


def _save_index_cache(index: ProductCatalogIndex) -> None:
    try:
        with PRODUCT_LIST_INDEX_CACHE.open("wb") as handle:
            pickle.dump(index, handle, protocol=pickle.HIGHEST_PROTOCOL)
    except OSError:
        pass


def annotate_foil_only_expansions(
    index: ProductCatalogIndex,
    guide: dict[int, dict],
) -> ProductCatalogIndex:
    """Mark expansions whose priced products are all foil-only in the guide."""
    from util.cardmarket_urls import guide_entry_finish_bias

    expansion_bias: dict[int, set[str]] = {}
    for product in index.by_id.values():
        bias = guide_entry_finish_bias(guide.get(product.id_product))
        if bias in {"unknown", "empty"}:
            continue
        expansion_bias.setdefault(product.id_expansion, set()).add(bias)
    foil_only = frozenset(
        expansion_id
        for expansion_id, biases in expansion_bias.items()
        if biases == {"foil"}
    )
    index.foil_only_expansions = foil_only
    return index


def load_product_catalog_index(
    *,
    force_download: bool = False,
    guide: dict[int, dict] | None = None,
    logger: logging.Logger | None = None,
) -> ProductCatalogIndex:
    global _CATALOG_MEMORY
    request_log = logger or log
    if not force_download and _CATALOG_MEMORY is not None:
        if guide is not None and not _CATALOG_MEMORY.foil_only_expansions:
            return annotate_foil_only_expansions(_CATALOG_MEMORY, guide)
        return _CATALOG_MEMORY

    ensure_product_list(force=force_download, logger=request_log)
    if force_download:
        _invalidate_product_index_cache()
    cached = _load_index_cache()
    if cached is not None:
        if guide is not None:
            cached = annotate_foil_only_expansions(cached, guide)
        if _CATALOG_MEMORY is None:
            request_log.info(
                "Loaded %s products from Cardmarket product list index cache",
                len(cached.by_id),
            )
        _CATALOG_MEMORY = cached
        return cached

    data = json.loads(PRODUCT_LIST_CACHE.read_text(encoding="utf-8"))
    index = _build_index(list(data.get("products") or []))
    if guide is not None:
        index = annotate_foil_only_expansions(index, guide)
    _save_index_cache(index)
    request_log.info("Loaded %s products from Cardmarket product list", len(index.by_id))
    _CATALOG_MEMORY = index
    return index


def find_metacard_foil_product(
    product_id: int,
    guide: dict[int, dict],
    catalog: ProductCatalogIndex | None = None,
) -> int | None:
    """Return a same-metacard sibling that carries foil guide prices.

    Prefers foil-only expansions (Star Trek surge foil) when several siblings
    exist. Returns None when no confident match exists.
    """
    from util.cardmarket_urls import guide_entry_finish_bias

    if catalog is None:
        catalog = load_product_catalog_index(guide=guide)
    elif not catalog.foil_only_expansions:
        catalog = annotate_foil_only_expansions(catalog, guide)

    source = catalog.by_id.get(int(product_id))
    if source is None:
        return None

    source_bias = guide_entry_finish_bias(guide.get(source.id_product))
    if source_bias in {"foil", "both"}:
        return None

    foil_candidates: list[CatalogProduct] = []
    for sibling in catalog.by_metacard.get(source.id_metacard) or ():
        if sibling.id_product == source.id_product:
            continue
        bias = guide_entry_finish_bias(guide.get(sibling.id_product))
        if bias == "foil":
            foil_candidates.append(sibling)

    if not foil_candidates:
        return None
    if len(foil_candidates) == 1:
        return foil_candidates[0].id_product

    preferred = [
        item
        for item in foil_candidates
        if item.id_expansion in catalog.foil_only_expansions
    ]
    pool = preferred or foil_candidates
    if len(pool) == 1:
        return pool[0].id_product
    # Stable choice: closest idProduct to the Scryfall-linked product.
    return min(pool, key=lambda item: (abs(item.id_product - source.id_product), item.id_product)).id_product

