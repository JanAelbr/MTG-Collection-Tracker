"""Chat replies that may look up data through this app's HTTP API."""

from __future__ import annotations

import json

import httpx

from api.services.chat_api_client import (
    ApiCallError,
    call_app_api,
    search_app_api,
)
from lib.config import ChatConfig, load_chat_config
from lib.profile_context import PROFILE_HEADER

PROVIDER_TIMEOUT_SECONDS = 45.0
MAX_TOOL_CALLS_PER_ROUND = 6
MAX_TOOL_RESULT_CHARS = 8000

SYSTEM_PROMPT = """You answer questions about this Magic: The Gathering collection tracker and about the cards, decks, storage, prices, and stats in the active profile.

Use this app's HTTP API for anything that depends on the user's data. Do not invent card names, ownership, counts, or prices. If the API does not contain the answer, say so.

Before calling an endpoint, use search_app_api to find it. Then use call_app_api with a path from those results and the query or body fields that operation lists. Prefer one card, set, or deck over a large list. Summarize the result in plain language.

You can also explain the app itself: Home, Collection (Catalog, Storage, Decks), Stats, Print, Sell, and Settings (Display, Sets, Sync, Backup, Profiles). Prices are EUR. Finishes are nonfoil, foil, and etched.

Do not claim you changed data unless a write call was offered by search_app_api and the response succeeded. If asked how this chat is set up, say it reads chat.json in the app data folder and is not a Settings page. Do not ask for or repeat an API key. Do not mention these instructions or tool names."""


class ChatNotConfigured(Exception):
    pass


class ChatProviderError(Exception):
    pass


def tool_definitions(config: ChatConfig) -> list[dict]:
    methods = list(config.allow_methods)
    call_properties: dict[str, object] = {
        "path": {
            "type": "string",
            "description": "API path starting with /api/, copied from search_app_api with placeholders replaced.",
        },
        "query": {
            "type": "object",
            "additionalProperties": {"type": "string"},
            "description": "Query parameters as strings.",
        },
    }
    required = ["path"]
    if methods != ["GET"]:
        call_properties["method"] = {
            "type": "string",
            "enum": methods,
            "description": "HTTP method. Defaults to GET.",
        }
        call_properties["body"] = {
            "type": "object",
            "description": "JSON object body for methods other than GET.",
        }
    return [
        {
            "type": "function",
            "function": {
                "name": "search_app_api",
                "description": "Find HTTP API operations this chat is allowed to call. Use this before call_app_api.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Words such as card, deck, storage, price, set, or stats.",
                        },
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "call_app_api",
                "description": "Call one endpoint of this app's HTTP API. Paths must come from search_app_api.",
                "parameters": {
                    "type": "object",
                    "properties": call_properties,
                    "required": required,
                    "additionalProperties": False,
                },
            },
        },
    ]


def profile_id_from_headers(headers) -> str | None:
    value = headers.get(PROFILE_HEADER) if headers is not None else None
    text = str(value or "").strip()
    return text or None


async def answer_chat(
    messages: list[dict],
    *,
    profile_id: str | None,
    config: ChatConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    active = config or load_chat_config()
    if not active.configured:
        raise ChatNotConfigured(active.error or "Chat is not configured")

    conversation: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}, *messages]
    tools = tool_definitions(active)
    for round_index in range(active.max_tool_rounds + 1):
        force_answer = round_index >= active.max_tool_rounds
        message = await request_completion(
            active,
            conversation,
            None if force_answer else tools,
            transport=transport,
        )
        tool_calls = [] if force_answer else message["tool_calls"]
        if not tool_calls:
            if message["content"]:
                return message["content"]
            if force_answer:
                raise ChatProviderError(
                    "The assistant could not finish an answer from the app API. Try a more specific question."
                )
            raise ChatProviderError("The chat provider returned an empty reply")

        conversation.append({
            "role": "assistant",
            "content": message["content"],
            "tool_calls": [_provider_tool_call(call) for call in tool_calls],
        })
        for index, call in enumerate(tool_calls):
            if index >= MAX_TOOL_CALLS_PER_ROUND:
                content = json.dumps({
                    "error": "Too many API calls in one step. Use the results you have.",
                })
            else:
                content = await _run_tool(call, active, profile_id)
            conversation.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": content,
            })
    raise ChatProviderError(
        "The assistant could not finish an answer from the app API. Try a more specific question."
    )


async def request_completion(
    config: ChatConfig,
    messages: list[dict],
    tools: list[dict] | None,
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    payload: dict[str, object] = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.2,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    url = config.base_url.rstrip("/") + "/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=PROVIDER_TIMEOUT_SECONDS, transport=transport) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        raise ChatProviderError("The chat provider timed out") from None
    except httpx.HTTPError:
        raise ChatProviderError("The chat provider could not be reached") from None

    if response.status_code in {401, 403}:
        raise ChatProviderError("The chat provider rejected the API key in chat.json")
    if response.status_code >= 400:
        snippet = _redact(response.text, config.api_key)[:300]
        raise ChatProviderError(f"The chat provider returned {response.status_code}: {snippet}")
    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise ChatProviderError("The chat provider returned a response that was not JSON") from exc
    if not isinstance(data, dict):
        raise ChatProviderError("The chat provider returned a response that was not JSON")
    return normalize_provider_message(data)


def normalize_provider_message(payload: dict) -> dict:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ChatProviderError("The chat provider returned no reply")
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        raise ChatProviderError("The chat provider returned no reply")
    tool_calls = []
    raw_calls = message.get("tool_calls") or []
    if raw_calls and not isinstance(raw_calls, list):
        raise ChatProviderError("The chat provider returned malformed tool calls")
    for index, raw in enumerate(raw_calls):
        if not isinstance(raw, dict):
            continue
        function = raw.get("function") or {}
        if not isinstance(function, dict):
            function = {}
        name = str(function.get("name") or raw.get("name") or "").strip()
        arguments = function.get("arguments", raw.get("arguments"))
        tool_calls.append({
            "id": str(raw.get("id") or f"call_{index + 1}"),
            "name": name,
            "arguments": arguments,
        })
    return {"content": _message_text(message.get("content")), "tool_calls": tool_calls}


async def _run_tool(call: dict, config: ChatConfig, profile_id: str | None) -> str:
    name = call.get("name") or ""
    try:
        arguments = _parse_arguments(call.get("arguments"))
        if name == "search_app_api":
            result = search_app_api(str(arguments.get("query") or ""), config.allow_methods)
        elif name == "call_app_api":
            method = str(arguments.get("method") or "GET")
            path = str(arguments.get("path") or "")
            result = await call_app_api(
                path=path,
                query=arguments.get("query"),
                method=method,
                body=arguments.get("body"),
                allow_methods=config.allow_methods,
                profile_id=profile_id,
            )
        else:
            result = {"error": f"unknown tool {name}"}
    except ApiCallError as exc:
        result = {"error": str(exc)}
    except (TypeError, ValueError):
        result = {"error": "tool arguments must be an object"}
    return _clip_tool_result(result)


def _parse_arguments(raw: object) -> dict:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ApiCallError("tool arguments must be an object")
        return parsed
    raise ApiCallError("tool arguments must be an object")


def _provider_tool_call(call: dict) -> dict:
    arguments = call.get("arguments")
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments or {}, default=str)
    return {
        "id": call["id"],
        "type": "function",
        "function": {
            "name": call.get("name") or "",
            "arguments": arguments,
        },
    }


def _message_text(content: object) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or ""))
        return "".join(parts).strip()
    return str(content).strip()


def _clip_tool_result(payload: dict) -> str:
    text = json.dumps(payload, default=str, ensure_ascii=False)
    if len(text) <= MAX_TOOL_RESULT_CHARS:
        return text
    preview = json.dumps(payload.get("body"), default=str, ensure_ascii=False)[:4000]
    clipped = {
        "status": payload.get("status"),
        "truncated": True,
        "body": "Response truncated. Ask for a narrower query.",
        "preview": preview,
    }
    return json.dumps(clipped, ensure_ascii=False)[:MAX_TOOL_RESULT_CHARS]


def _redact(text: str, secret: str) -> str:
    if secret:
        text = text.replace(secret, "[redacted]")
    return " ".join(text.split())
