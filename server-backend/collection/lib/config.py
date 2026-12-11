"""Shared path configuration for the MTG collection tracker."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

COLLECTION_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = COLLECTION_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = REPO_ROOT / "server-frontend"


def resolve_frontend_dist() -> Path:
    override = (os.environ.get("MTG_FRONTEND_DIST") or "").strip()
    if override:
        return Path(override)
    return FRONTEND_DIR / "dist"


FRONTEND_DIST = resolve_frontend_dist()

APP_TITLE = "MTG - Collection tracker"
HTTP_USER_AGENT = "MtgCollectionTracker/1.0"
APP_DATA_DIR_NAME = "MtgCollectionTracker"


def default_app_data_dir() -> Path:
    override = (os.environ.get("MTG_APP_DATA_DIR") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_DATA_DIR_NAME
    return Path.home() / APP_DATA_DIR_NAME


APP_DATA_DIR = default_app_data_dir()
APP_CACHE_DIR = APP_DATA_DIR / "cache"


def resolve_db_path(app_data_dir: Path | None = None) -> Path:
    """Legacy single-file database (pre multi-profile); only read by the layout migration."""
    target_dir = app_data_dir or APP_DATA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / "collection.db"


LEGACY_DB_PATH = resolve_db_path()
APP_DB_PATH = APP_DATA_DIR / "app.db"
CATALOG_DB_PATH = APP_DATA_DIR / "catalog.db"
PROFILES_DIR = APP_DATA_DIR / "profiles"
PROFILES_TRASH_DIR = PROFILES_DIR / ".trash"
BACKUPS_DIR = APP_DATA_DIR / "backups"
PROFILE_DB_FILENAME = "profile.db"
PROFILE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


def is_valid_profile_id(profile_id: str | None) -> bool:
    return bool(profile_id) and bool(PROFILE_ID_PATTERN.match(str(profile_id)))


def profile_dir(profile_id: str, profiles_dir: Path | None = None) -> Path:
    if not is_valid_profile_id(profile_id):
        raise ValueError(f"Invalid profile id: {profile_id!r}")
    return (profiles_dir or PROFILES_DIR) / profile_id


def profile_db_path(profile_id: str, profiles_dir: Path | None = None) -> Path:
    return profile_dir(profile_id, profiles_dir) / PROFILE_DB_FILENAME


DATA_DIR = REPO_ROOT / "data"
ART_STYLES_DIR = DATA_DIR / "art_styles"

EXCLUDED_SET_CODES = frozenset({"EXAMPLE"})

# Legacy or mistaken set codes mapped to Scryfall's canonical code.
SET_CODE_ALIASES: dict[str, str] = {
    "PLIST": "PLST",
}


def normalize_set_code(set_code: str | None) -> str:
    normalized = str(set_code or "").strip().upper()
    if not normalized:
        return ""
    return SET_CODE_ALIASES.get(normalized, normalized)


def canonical_set_code_lower(set_code: str | None) -> str:
    return normalize_set_code(set_code).lower()


# Chat provider settings live in app data, next to the databases, not in the repo
# and not in the in-app Settings screens. Edit chat.json on disk.
CHAT_CONFIG_FILENAME = "chat.json"
CHAT_HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"})
DEFAULT_CHAT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_CHAT_METHODS = ("GET",)
DEFAULT_CHAT_TOOL_ROUNDS = 4
MAX_CHAT_TOOL_ROUNDS = 8
MAX_CHAT_CONFIG_BYTES = 32_000


def chat_config_path() -> Path:
    override = (os.environ.get("MTG_CHAT_CONFIG") or "").strip()
    if override:
        return Path(override)
    return APP_DATA_DIR / CHAT_CONFIG_FILENAME


@dataclass(frozen=True)
class ChatConfig:
    path: Path
    configured: bool
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    allow_methods: tuple[str, ...] = DEFAULT_CHAT_METHODS
    max_tool_rounds: int = DEFAULT_CHAT_TOOL_ROUNDS
    error: str | None = None

    def __repr__(self) -> str:
        return (
            f"ChatConfig(path={self.path!s}, configured={self.configured}, "
            f"model={self.model!r}, error={self.error!r})"
        )

    def status(self) -> dict[str, object]:
        """Public status. Never includes the provider URL or API key."""
        return {
            "configured": self.configured,
            "model": self.model if self.configured else None,
            "configPath": str(self.path),
            "error": self.error,
        }


def _chat_unconfigured(path: Path, error: str | None) -> ChatConfig:
    return ChatConfig(path=path, configured=False, error=error)


def _chat_value(data: dict, *names: str):
    for name in names:
        if name in data:
            return data[name]
    return None


def _normalize_chat_base_url(value: object) -> str:
    text = DEFAULT_CHAT_BASE_URL if value is None else str(value).strip()
    if not text:
        text = DEFAULT_CHAT_BASE_URL
    parts = urlsplit(text)
    host = (parts.hostname or "").strip()
    if parts.scheme not in {"http", "https"} or not host:
        raise ValueError("baseUrl must be an http(s) URL")
    return text.rstrip("/")


def load_chat_config(path: Path | None = None) -> ChatConfig:
    """Read the on-disk chat provider config. Missing file means chat is off."""
    target = path or chat_config_path()
    if not target.exists():
        return _chat_unconfigured(target, None)
    if not target.is_file():
        return _chat_unconfigured(target, "chat.json must be a file")
    try:
        size = target.stat().st_size
    except OSError:
        return _chat_unconfigured(target, "chat.json could not be read")
    if size > MAX_CHAT_CONFIG_BYTES:
        return _chat_unconfigured(target, "chat.json is too large")
    try:
        raw = target.read_text(encoding="utf-8-sig")
    except OSError:
        return _chat_unconfigured(target, "chat.json could not be read")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _chat_unconfigured(target, "chat.json is not valid JSON")
    if not isinstance(data, dict):
        return _chat_unconfigured(target, "chat.json must be a JSON object")

    enabled = _chat_value(data, "enabled")
    if enabled is None:
        enabled = True
    if not isinstance(enabled, bool):
        return _chat_unconfigured(target, "chat.json enabled must be true or false")
    if not enabled:
        return _chat_unconfigured(target, "Chat is turned off in chat.json")

    try:
        base_url = _normalize_chat_base_url(_chat_value(data, "baseUrl", "base_url"))
    except ValueError as exc:
        return _chat_unconfigured(target, str(exc))

    model_value = _chat_value(data, "model")
    model = "" if model_value is None else str(model_value).strip()
    if not model:
        return _chat_unconfigured(target, "chat.json needs a model")
    if len(model) > 120 or any(char in model for char in "\r\n"):
        return _chat_unconfigured(target, "model must be a single line")

    key_value = _chat_value(data, "apiKey", "api_key")
    api_key = "" if key_value is None else str(key_value).strip()
    if any(char in api_key for char in "\r\n"):
        return _chat_unconfigured(target, "apiKey must be a single line")
    if len(api_key) > 2000:
        return _chat_unconfigured(target, "apiKey is too long")
    if api_key == "your-key":
        return _chat_unconfigured(target, "Replace your-key in chat.json with a real API key")
    host = (urlsplit(base_url).hostname or "").lower().rstrip(".")
    if host == "api.openai.com" and not api_key:
        return _chat_unconfigured(target, "chat.json needs an apiKey for the OpenAI API")

    raw_methods = _chat_value(data, "allowMethods", "allow_methods")
    if raw_methods is None:
        methods = DEFAULT_CHAT_METHODS
    else:
        if not isinstance(raw_methods, list) or not raw_methods:
            return _chat_unconfigured(target, "allowMethods must be a non-empty list")
        cleaned: list[str] = []
        for item in raw_methods:
            method = str(item).strip().upper()
            if method not in CHAT_HTTP_METHODS:
                return _chat_unconfigured(target, f"allowMethods cannot include {method or 'an empty method'}")
            if method not in cleaned:
                cleaned.append(method)
        methods = tuple(cleaned)

    raw_rounds = _chat_value(data, "maxToolRounds", "max_tool_rounds")
    if raw_rounds is None:
        rounds = DEFAULT_CHAT_TOOL_ROUNDS
    elif isinstance(raw_rounds, bool) or not isinstance(raw_rounds, int):
        return _chat_unconfigured(target, "maxToolRounds must be an integer")
    elif not 1 <= raw_rounds <= MAX_CHAT_TOOL_ROUNDS:
        return _chat_unconfigured(
            target,
            f"maxToolRounds must be from 1 to {MAX_CHAT_TOOL_ROUNDS}",
        )
    else:
        rounds = raw_rounds

    return ChatConfig(
        path=target,
        configured=True,
        base_url=base_url,
        api_key=api_key,
        model=model,
        allow_methods=methods,
        max_tool_rounds=rounds,
    )
