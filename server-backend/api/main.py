import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect

from api.db import connect_profile
from api.profile_middleware import ProfileContextMiddleware
from api.routers import (
    backup,
    cards,
    chat,
    deck_builder,
    decks,
    favorites,
    health,
    manager,
    meta,
    prices,
    profiles,
    reports,
    sales,
    settings,
    stats,
    storage,
)
from lib.config import FRONTEND_DIST, load_chat_config
from lib.db import single_database_path
from lib.run_log import configure_logging, get_logger
from util.storage_layout import bootstrap_storage

OPENAPI_PATH_PREFIXES = ("docs", "redoc", "openapi.json")
log = get_logger(__name__)


def _verbose_logging_enabled() -> bool:
    return os.environ.get("LOTR_VERBOSE", "").strip().lower() in {"1", "true", "yes", "on"}


def _preload_price_guide() -> None:
    """Warm the in-memory Cardmarket guide cache so the first pricing request
    (card detail, cold report) doesn't pay the ~125k-product JSON/pickle load."""
    from util.cardmarket_prices import load_price_guide_index

    try:
        guide = load_price_guide_index(logger=log)
        log.info("Preloaded Cardmarket price guide (%s products)", len(guide))
    except Exception:
        # Non-fatal: first-ever run with no cache file and no network will hit
        # this; pricing endpoints fall back to a lazy load on first use.
        log.warning("Could not preload Cardmarket price guide at startup", exc_info=True)


def _reconcile_profile_storage(profile_id: str) -> None:
    from api.services.decks_service import reconcile_all_deck_owned_storage

    conn = connect_profile(profile_id)
    try:
        result = reconcile_all_deck_owned_storage(conn)
        if result.get("claimedToDeck") or result.get("movedToStorage"):
            log.info(
                "Deck storage reconcile (%s): claimed=%s released=%s rows=%s",
                profile_id,
                result.get("claimedToDeck"),
                result.get("movedToStorage"),
                result.get("ownedRows"),
            )
        conn.commit()
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging(verbose=_verbose_logging_enabled())
    log.info("API starting")
    try:
        if single_database_path() is None:
            for profile_id in bootstrap_storage():
                _reconcile_profile_storage(profile_id)
        _preload_price_guide()
        log.info("API ready")
    except Exception:
        log.exception("API startup failed during storage bootstrap")
        raise
    _log_chat_config()
    yield
    log.info("API shutting down")


app = FastAPI(
    title="MTG Collection API",
    version="0.1.0",
    description=(
        "Interactive API for the MTG collection tracker (collection browser, decks, storage, "
        "stats, and price sync). Use Swagger UI below to explore endpoints and try requests."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "health", "description": "Service health checks."},
        {
            "name": "profiles",
            "description": (
                "Collection profiles. Every other endpoint is scoped to the profile in the "
                "X-Profile-Id header (default profile when omitted)."
            ),
        },
        {"name": "meta", "description": "App metadata (price freshness, cache epoch)."},
        {"name": "settings", "description": "User preferences and favourites."},
        {"name": "favorites", "description": "Favourite sets, art styles, and cards."},
        {"name": "reports", "description": "Collection report payloads for the UI."},
        {"name": "stats", "description": "Aggregated collection statistics."},
        {"name": "decks", "description": "Commander deck lists and browse data."},
        {"name": "builder", "description": "Commander deck builder and generation."},
        {"name": "cards", "description": "Single-card detail lookups."},
        {"name": "manager", "description": "Set manager: ownership, art styles, favourites."},
        {"name": "storage", "description": "Physical storage locations and assignments."},
        {"name": "sales", "description": "For-sale listings and sold archive."},
        {"name": "prices", "description": "Cardmarket price sync."},
        {"name": "backup", "description": "Collection backup export and restore."},
        {
            "name": "chat",
            "description": (
                "Questions about the collection and cards. The assistant calls this HTTP API. "
                "Provider settings are read from chat.json in the app data folder, not from Settings."
            ),
        },
    ],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, ClientDisconnect):
        return Response(status_code=499)
    if isinstance(exc, RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": exc.errors()})
    if isinstance(exc, (HTTPException, StarletteHTTPException)):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    log.exception(
        "Unhandled error on %s %s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/api/docs", include_in_schema=False)
async def api_docs_redirect() -> RedirectResponse:
    return RedirectResponse(url="/docs")

# Registered before CORS so CORS stays outermost and also wraps profile 404s.
app.add_middleware(ProfileContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["ETag", "X-Cache-Epoch", "Cache-Control"],
)

app.include_router(health.router, prefix="/api")
app.include_router(profiles.router, prefix="/api")
app.include_router(meta.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(favorites.router, prefix="/api")
app.include_router(storage.router, prefix="/api")
app.include_router(sales.router, prefix="/api")
app.include_router(manager.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(stats.router, prefix="/api")
app.include_router(decks.router, prefix="/api")
app.include_router(deck_builder.router, prefix="/api")
app.include_router(cards.router, prefix="/api")
app.include_router(prices.router, prefix="/api")
app.include_router(backup.router, prefix="/api")
app.include_router(chat.router, prefix="/api")


def _log_chat_config() -> None:
    chat_config = load_chat_config()
    if chat_config.configured:
        log.info("Chat ready (model %s)", chat_config.model)
        return
    if chat_config.error:
        log.warning("Chat disabled: %s (%s)", chat_config.error, chat_config.path)
        return
    log.info("Chat is not configured (%s)", chat_config.path)


def _mount_frontend() -> None:
    if not FRONTEND_DIST.is_dir():
        return

    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        root_segment = full_path.split("/", 1)[0] if full_path else ""
        if root_segment in OPENAPI_PATH_PREFIXES or full_path.startswith("docs/"):
            raise HTTPException(status_code=404, detail="Not found")

        if full_path:
            candidate = FRONTEND_DIST / full_path
            if candidate.is_file():
                return FileResponse(candidate)

        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend build not found")


_mount_frontend()
