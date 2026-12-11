"""Call this app's public HTTP API for chat. No database or service imports."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote, urlsplit

import httpx

from lib.config import is_valid_profile_id
from lib.profile_context import PROFILE_HEADER
from lib.run_log import get_logger

log = get_logger(__name__)

API_CALL_TIMEOUT_SECONDS = 20.0
MAX_QUERY_PARAMS = 40
MAX_QUERY_VALUE_CHARS = 500
MAX_BODY_CHARS = 4000
_CATALOG_CACHE: list[dict] | None = None
_METHOD_KEYS = {"get", "post", "put", "patch", "delete", "head"}
_QUERY_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]{0,63}$")


class ApiCallError(Exception):
    """The chat tool asked for an API call this app will not make."""


def blocked_reason(method: str, path: str) -> str | None:
    """Endpoints chat must not call, even when the config allows the verb."""
    if path == "/api/chat" or path.startswith("/api/chat/"):
        return "that endpoint is not available to chat"
    if path == "/api/backup" or path.startswith("/api/backup/"):
        return "that endpoint is not available to chat"
    if method != "GET" and (path == "/api/profiles" or path.startswith("/api/profiles/")):
        return "profile changes are not available to chat"
    if method != "GET" and (path == "/api/prices" or path.startswith("/api/prices/")):
        return "price sync is not available to chat"
    return None


def normalize_api_path(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        raise ApiCallError("path is required")
    if "\\" in text or "\x00" in text:
        raise ApiCallError("path must be an /api/ path on this app")
    parts = urlsplit(text)
    if parts.scheme or parts.netloc:
        raise ApiCallError("path must be an /api/ path on this app, without a host")
    if parts.query or parts.fragment:
        raise ApiCallError("put query parameters in query, not in the path")
    path = _fully_unquote(parts.path or "")
    if len(path) > 1:
        path = path.rstrip("/")
    if not path.startswith("/api/"):
        raise ApiCallError("path must start with /api/")
    if ".." in path.split("/"):
        raise ApiCallError("path cannot contain ..")
    return path


def normalize_query(query: object) -> dict[str, str]:
    if query is None:
        return {}
    if not isinstance(query, dict):
        raise ApiCallError("query must be an object")
    if len(query) > MAX_QUERY_PARAMS:
        raise ApiCallError("too many query parameters")
    cleaned: dict[str, str] = {}
    for key, value in query.items():
        name = str(key).strip()
        if not _QUERY_NAME.fullmatch(name):
            raise ApiCallError(f"invalid query parameter {key!r}")
        if isinstance(value, (dict, list)):
            raise ApiCallError(f"query parameter {name} must be a single value")
        text = "" if value is None else str(value)
        if len(text) > MAX_QUERY_VALUE_CHARS:
            raise ApiCallError(f"query parameter {name} is too long")
        cleaned[name] = text
    return cleaned


def normalize_body(body: object) -> dict | None:
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ApiCallError("body must be an object")
    encoded = json.dumps(body, default=str)
    if len(encoded) > MAX_BODY_CHARS:
        raise ApiCallError("body is too large")
    return body


def path_matches(template: str, path: str) -> bool:
    template_parts = [part for part in template.split("/") if part]
    path_parts = [part for part in path.split("/") if part]
    if len(template_parts) != len(path_parts):
        return False
    for expected, actual in zip(template_parts, path_parts):
        if expected.startswith("{") and expected.endswith("}"):
            if not actual:
                return False
            continue
        if expected != actual:
            return False
    return True


def build_api_catalog(spec: dict) -> list[dict]:
    """Compact public operations from an OpenAPI document."""
    operations: list[dict] = []
    for path, path_item in (spec.get("paths") or {}).items():
        if not isinstance(path_item, dict) or not str(path).startswith("/api/"):
            continue
        for method, operation in path_item.items():
            if method.lower() not in _METHOD_KEYS or not isinstance(operation, dict):
                continue
            verb = method.upper()
            if blocked_reason(verb, path):
                continue
            parameters = _parameters(spec, path_item, operation)
            summary = _clip(operation.get("summary") or "", 180)
            description = _clip(operation.get("description") or "", 240)
            tag = ""
            tags = operation.get("tags") or []
            if tags:
                tag = str(tags[0])
            record = {
                "method": verb,
                "path": path,
                "tag": tag,
                "summary": summary,
                "parameters": parameters,
            }
            record["haystack"] = _haystack(record, description)
            operations.append(record)
    operations.sort(key=lambda item: (item["path"], item["method"]))
    return operations


def get_api_catalog() -> list[dict]:
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        from api.main import app

        _CATALOG_CACHE = build_api_catalog(app.openapi())
    return _CATALOG_CACHE


def search_catalog(
    catalog: list[dict],
    query: str,
    allow_methods: tuple[str, ...] | set[str],
    *,
    limit: int = 12,
) -> dict:
    text = " ".join((query or "").split())
    if not text:
        return {"error": "query is required"}
    text = text[:200]
    terms = [term for term in text.lower().split() if term]
    allowed = {method.upper() for method in allow_methods}
    scored: list[tuple[int, str, dict]] = []
    for operation in catalog:
        if operation["method"] not in allowed:
            continue
        if blocked_reason(operation["method"], operation["path"]):
            continue
        score = 0
        path_text = operation["path"].lower()
        haystack = operation.get("haystack") or ""
        for term in terms:
            if term in path_text:
                score += 3
            if term in haystack:
                score += 1
        if score:
            scored.append((score, operation["path"], operation))
    scored.sort(key=lambda item: (-item[0], item[1], item[2]["method"]))
    matches = [_public_operation(item[2]) for item in scored[:limit]]
    if not matches:
        return {
            "matches": [],
            "hint": "No matching API operations. Try card, deck, storage, price, set, or stats.",
        }
    return {"matches": matches}


def search_app_api(query: str, allow_methods: tuple[str, ...]) -> dict:
    return search_catalog(get_api_catalog(), query, allow_methods)


async def call_app_api(
    *,
    path: str,
    query: object = None,
    method: str = "GET",
    body: object = None,
    allow_methods: tuple[str, ...],
    profile_id: str | None,
    app=None,
    catalog: list[dict] | None = None,
) -> dict:
    """Perform one HTTP call against this app and return status plus JSON body."""
    verb = (method or "GET").strip().upper()
    if verb not in allow_methods:
        raise ApiCallError(f"chat config does not allow {verb} requests")
    api_path = normalize_api_path(path)
    reason = blocked_reason(verb, api_path)
    if reason:
        raise ApiCallError(reason)
    params = normalize_query(query)
    payload = normalize_body(body)
    if verb == "GET" and payload is not None:
        raise ApiCallError("GET does not take a body")
    operations = catalog if catalog is not None else get_api_catalog()
    if not any(
        operation["method"] == verb and path_matches(operation["path"], api_path)
        for operation in operations
    ):
        raise ApiCallError("that path is not part of this app's API")

    if app is None:
        from api.main import app as fastapi_app

        app = fastapi_app
    headers = {"Accept": "application/json"}
    if profile_id and is_valid_profile_id(profile_id):
        headers[PROFILE_HEADER] = profile_id

    log.info("Chat API %s %s", verb, api_path)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://mtg-app",
            timeout=API_CALL_TIMEOUT_SECONDS,
        ) as client:
            response = await client.request(
                verb,
                api_path,
                params=params or None,
                json=payload if verb != "GET" else None,
                headers=headers,
            )
    except httpx.HTTPError as exc:
        raise ApiCallError("the app API could not be reached") from exc

    return {"status": response.status_code, "body": _response_body(response)}


def _fully_unquote(value: str) -> str:
    current = value
    for _ in range(3):
        decoded = unquote(current)
        if decoded == current:
            return current
        current = decoded
    return current


def _clip(value: object, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _resolve_ref(spec: dict, ref: str) -> dict:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return {}
    node: object = spec
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return {}
        node = node[part]
    return node if isinstance(node, dict) else {}


def _schema_type(schema: dict) -> str:
    value = schema.get("type")
    if isinstance(value, list):
        return ",".join(str(item) for item in value if item != "null")
    return str(value or "")


def _parameters(spec: dict, path_item: dict, operation: dict) -> list[dict]:
    raw: list[dict] = []
    raw.extend(path_item.get("parameters") or [])
    raw.extend(operation.get("parameters") or [])
    seen: set[tuple[str, str]] = set()
    result: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if "$ref" in item:
            item = _resolve_ref(spec, item["$ref"])
        location = str(item.get("in") or "query")
        if location == "header":
            continue
        name = str(item.get("name") or "").strip()
        if not name or (location, name) in seen:
            continue
        seen.add((location, name))
        schema = item.get("schema") or {}
        if isinstance(schema, dict) and "$ref" in schema:
            schema = _resolve_ref(spec, schema["$ref"])
        if not isinstance(schema, dict):
            schema = {}
        result.append({
            "name": name,
            "in": location,
            "required": bool(item.get("required")),
            "type": _schema_type(schema),
            "description": _clip(item.get("description") or schema.get("description") or "", 120),
        })
        if len(result) >= 24:
            return result

    body = operation.get("requestBody") or {}
    if isinstance(body, dict) and "$ref" in body:
        body = _resolve_ref(spec, body["$ref"])
    content = (body.get("content") or {}) if isinstance(body, dict) else {}
    json_body = content.get("application/json") or {}
    schema = json_body.get("schema") or {}
    if isinstance(schema, dict) and "$ref" in schema:
        schema = _resolve_ref(spec, schema["$ref"])
    if isinstance(schema, dict):
        required = set(schema.get("required") or [])
        properties = schema.get("properties") or {}
        if isinstance(properties, dict):
            for name, prop in list(properties.items())[:20]:
                if len(result) >= 24:
                    break
                if isinstance(prop, dict) and "$ref" in prop:
                    prop = _resolve_ref(spec, prop["$ref"])
                if not isinstance(prop, dict):
                    prop = {}
                result.append({
                    "name": str(name),
                    "in": "body",
                    "required": name in required,
                    "type": _schema_type(prop),
                    "description": _clip(prop.get("description") or "", 120),
                })
    return result


def _haystack(record: dict, description: str) -> str:
    parts = [
        record["method"],
        record["path"],
        record["tag"],
        record["summary"],
        description,
    ]
    for parameter in record["parameters"]:
        parts.append(parameter["name"])
        parts.append(parameter.get("description") or "")
    return " ".join(parts).lower()


def _public_operation(operation: dict) -> dict:
    return {
        "method": operation["method"],
        "path": operation["path"],
        "tag": operation["tag"],
        "summary": operation["summary"],
        "parameters": operation["parameters"],
    }


def _response_body(response: httpx.Response):
    content_type = (response.headers.get("content-type") or "").lower()
    raw = response.content or b""
    if len(raw) > 100_000:
        raw = raw[:100_000]
    if "json" in content_type:
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    if content_type.startswith("text/") or "json" in content_type or not content_type:
        return raw.decode("utf-8", errors="replace")
    return f"non-text response ({content_type or 'unknown type'}, {len(response.content)} bytes)"
