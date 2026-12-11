import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runpy

runpy.run_path(str(Path(__file__).resolve().with_name("_paths.py")))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402
from api.services.chat_api_client import (  # noqa: E402
    ApiCallError,
    build_api_catalog,
    call_app_api,
    get_api_catalog,
    normalize_api_path,
    path_matches,
    search_app_api,
    search_catalog,
)
from api.services.chat_service import (  # noqa: E402
    ChatProviderError,
    answer_chat,
    normalize_provider_message,
    request_completion,
)
from lib.config import (  # noqa: E402
    APP_DATA_DIR,
    ChatConfig,
    chat_config_path,
    load_chat_config,
)
from lib.db import use_single_database  # noqa: E402

SECRET = "sk-test-secret-value"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _configured(path: Path, **overrides) -> ChatConfig:
    values = {
        "path": path,
        "configured": True,
        "base_url": "http://127.0.0.1:9/v1",
        "api_key": SECRET,
        "model": "test-model",
        "allow_methods": ("GET",),
        "max_tool_rounds": 4,
    }
    values.update(overrides)
    return ChatConfig(**values)


class ChatConfigTests(unittest.TestCase):
    def test_default_path_is_app_data_outside_the_repo(self):
        with patch.dict(os.environ, {"MTG_CHAT_CONFIG": ""}, clear=False):
            path = chat_config_path()

        self.assertEqual(path, APP_DATA_DIR / "chat.json")
        self.assertFalse(path.is_relative_to(REPO_ROOT))

    def test_chat_json_is_gitignored(self):
        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("chat.json", gitignore)

    def test_missing_file_is_not_configured(self):
        missing = Path(tempfile.gettempdir()) / "missing-mtg-chat.json"
        config = load_chat_config(missing)

        self.assertFalse(missing.exists())
        self.assertFalse(config.configured)
        self.assertIsNone(config.error)
        self.assertNotIn("apiKey", config.status())
        self.assertIsNone(config.status()["model"])

    def test_openai_config_requires_a_real_key(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.json"
            path.write_text(json.dumps({"model": "gpt-4o-mini", "apiKey": "your-key"}), encoding="utf-8")
            config = load_chat_config(path)

        self.assertFalse(config.configured)
        self.assertIn("real API key", config.error or "")
        self.assertEqual(config.api_key, "")
        self.assertNotIn("apiKey", config.status())

    def test_local_provider_can_omit_the_key(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.json"
            path.write_text(
                json.dumps({
                    "baseUrl": "http://127.0.0.1:11434/v1",
                    "model": "local-model",
                    "allow_methods": ["GET", "POST"],
                    "max_tool_rounds": 2,
                }),
                encoding="utf-8",
            )
            config = load_chat_config(path)

        self.assertTrue(config.configured)
        self.assertEqual(config.model, "local-model")
        self.assertEqual(config.api_key, "")
        self.assertEqual(config.allow_methods, ("GET", "POST"))
        self.assertEqual(config.max_tool_rounds, 2)
        self.assertNotIn("apiKey", config.status())
        self.assertNotIn("baseUrl", config.status())

    def test_invalid_json_does_not_echo_the_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.json"
            path.write_text('{"apiKey": "super-secret", ', encoding="utf-8")
            config = load_chat_config(path)

        self.assertFalse(config.configured)
        self.assertEqual(config.error, "chat.json is not valid JSON")
        self.assertNotIn("super-secret", repr(config))
        self.assertNotIn("super-secret", json.dumps(config.status()))

    def test_disabled_flag_turns_chat_off(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.json"
            path.write_text(
                json.dumps({"enabled": False, "model": "gpt-4o-mini", "apiKey": SECRET}),
                encoding="utf-8",
            )
            config = load_chat_config(path)

        self.assertFalse(config.configured)
        self.assertIn("turned off", config.error or "")
        self.assertNotIn(SECRET, json.dumps(config.status()))


class ChatApiClientTests(unittest.TestCase):
    def test_chat_modules_do_not_touch_internal_services(self):
        services = REPO_ROOT / "server-backend" / "api" / "services"
        for name in ("chat_api_client.py", "chat_service.py"):
            source = (services / name).read_text(encoding="utf-8")
            self.assertNotIn("sqlite3", source)
            self.assertNotIn("get_db", source)
            self.assertNotIn("card_service", source)
            self.assertNotIn("decks_service", source)

    def test_path_rules(self):
        self.assertEqual(normalize_api_path("/api/health"), "/api/health")
        self.assertTrue(path_matches("/api/cards/{set_code}/{collector_number}", "/api/cards/LTR/1"))
        self.assertFalse(path_matches("/api/cards/{set_code}/{collector_number}", "/api/cards/LTR"))
        for raw in (
            "http://127.0.0.1/api/health",
            "//evil.example/api/health",
            "/api/../health",
            "/api/health?x=1",
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(ApiCallError):
                    normalize_api_path(raw)

    def test_catalog_hides_chat_and_backup(self):
        catalog = get_api_catalog()
        paths = {item["path"] for item in catalog}
        self.assertIn("/api/health", paths)
        self.assertIn("/api/cards/{set_code}/{collector_number}", paths)
        self.assertFalse(any(path.startswith("/api/chat") for path in paths))
        self.assertFalse(any(path.startswith("/api/backup") for path in paths))

        health = search_app_api("health", ("GET",))
        self.assertTrue(any(item["path"] == "/api/health" for item in health["matches"]))
        backup = search_app_api("backup export", ("GET",))
        self.assertFalse(any("backup" in item["path"] for item in backup["matches"]))

    def test_search_catalog_respects_allowed_methods(self):
        catalog = build_api_catalog({
            "paths": {
                "/api/cards/{set_code}/{collector_number}": {
                    "get": {"summary": "Card detail", "tags": ["cards"]},
                    "delete": {"summary": "Delete card", "tags": ["cards"]},
                },
            },
        })
        found = search_catalog(catalog, "card", ("GET",))
        self.assertEqual([item["method"] for item in found["matches"]], ["GET"])

    def test_call_app_api_reads_health_over_http(self):
        result = asyncio.run(call_app_api(
            path="/api/health",
            allow_methods=("GET",),
            profile_id=None,
        ))

        self.assertEqual(result["status"], 200)
        self.assertEqual(result["body"], {"ok": True})

    def test_call_app_api_rejects_writes_backup_and_unknown_paths(self):
        cases = (
            {"path": "/api/health", "method": "POST"},
            {"path": "/api/backup/export", "method": "GET"},
            {"path": "/api/chat/messages", "method": "GET"},
            {"path": "/api/not-a-route", "method": "GET"},
        )
        for case in cases:
            with self.subTest(**case):
                with self.assertRaises(ApiCallError):
                    asyncio.run(call_app_api(
                        path=case["path"],
                        method=case["method"],
                        allow_methods=("GET", "POST"),
                        profile_id=None,
                    ))

    def test_call_app_api_forwards_only_a_valid_profile_header(self):
        captured = {}

        async def echo_app(scope, receive, send):
            if scope["type"] != "http":
                return
            headers = {key.decode(): value.decode() for key, value in scope["headers"]}
            captured["profile"] = headers.get("x-profile-id", "")
            body = b'{"ok": true}'
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            })
            await send({"type": "http.response.body", "body": body})

        catalog = [{
            "method": "GET",
            "path": "/api/echo/{item}",
            "summary": "Echo",
            "tag": "test",
            "parameters": [],
            "haystack": "echo",
        }]
        profile_id = "a" * 32
        result = asyncio.run(call_app_api(
            path="/api/echo/sol-ring",
            allow_methods=("GET",),
            profile_id=profile_id,
            app=echo_app,
            catalog=catalog,
        ))

        self.assertEqual(result["status"], 200)
        self.assertEqual(captured["profile"], profile_id)

        asyncio.run(call_app_api(
            path="/api/echo/sol-ring",
            allow_methods=("GET",),
            profile_id="not-a-profile",
            app=echo_app,
            catalog=catalog,
        ))
        self.assertEqual(captured["profile"], "")


class ChatServiceTests(unittest.TestCase):
    def test_normalize_provider_message_reads_tool_calls(self):
        message = normalize_provider_message({
            "choices": [{
                "message": {
                    "content": "",
                    "tool_calls": [{
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "call_app_api",
                            "arguments": "{\"path\": \"/api/health\"}",
                        },
                    }],
                },
            }],
        })

        self.assertEqual(message["tool_calls"][0]["name"], "call_app_api")
        self.assertEqual(message["tool_calls"][0]["arguments"], "{\"path\": \"/api/health\"}")

    def test_provider_errors_do_not_include_the_api_key(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers["authorization"], f"Bearer {SECRET}")
            body = json.loads(request.content.decode())
            self.assertNotIn(SECRET, json.dumps(body))
            return httpx.Response(500, text=f"boom {SECRET}")

        config = _configured(Path("chat.json"))
        with self.assertRaises(ChatProviderError) as caught:
            asyncio.run(request_completion(
                config,
                [{"role": "user", "content": "Hi"}],
                None,
                transport=httpx.MockTransport(handler),
            ))

        self.assertNotIn(SECRET, str(caught.exception))
        self.assertIn("[redacted]", str(caught.exception))

    def test_answer_uses_the_http_api(self):
        seen = {"calls": 0}

        async def fake_completion(config, messages, tools, transport=None):
            seen["calls"] += 1
            if seen["calls"] == 1:
                self.assertIsNotNone(tools)
                return {
                    "content": "",
                    "tool_calls": [{
                        "id": "call_health",
                        "name": "call_app_api",
                        "arguments": {"path": "/api/health"},
                    }],
                }
            tool = next(item for item in messages if item["role"] == "tool")
            self.assertNotIn(SECRET, tool["content"])
            self.assertIn('"ok": true', tool["content"])
            return {"content": "The app is up.", "tool_calls": []}

        with patch("api.services.chat_service.request_completion", fake_completion):
            reply = asyncio.run(answer_chat(
                [{"role": "user", "content": "Is the app up?"}],
                profile_id=None,
                config=_configured(Path("chat.json")),
            ))

        self.assertEqual(reply, "The app is up.")
        self.assertEqual(seen["calls"], 2)


class ChatEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.temp_dir.name)
        self.db_path = root / "test.db"
        self.db_path.write_bytes(b"")
        self.config_path = root / "chat.json"
        self._db = use_single_database(self.db_path)
        self._db.__enter__()
        self._env = patch.dict(os.environ, {"MTG_CHAT_CONFIG": str(self.config_path)})
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        self._db.__exit__(None, None, None)
        self.temp_dir.cleanup()

    def test_status_hides_secrets_and_reports_the_config_path(self):
        self.config_path.write_text(json.dumps({
            "baseUrl": "http://127.0.0.1:9/v1",
            "apiKey": SECRET,
            "model": "demo-model",
        }), encoding="utf-8")

        response = self.client.get("/api/chat")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {"configured", "model", "configPath", "error"})
        self.assertTrue(response.json()["configured"])
        self.assertEqual(response.json()["model"], "demo-model")
        self.assertEqual(response.json()["configPath"], str(self.config_path))
        self.assertNotIn(SECRET, response.text)
        self.assertNotIn("127.0.0.1:9", response.text)

    def test_messages_require_configuration(self):
        response = self.client.post("/api/chat/messages", json={
            "messages": [{"role": "user", "content": "How many cards do I own?"}],
        })

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("apiKey", response.text)

    def test_messages_answer_through_the_api(self):
        self.config_path.write_text(json.dumps({
            "baseUrl": "http://127.0.0.1:9/v1",
            "apiKey": SECRET,
            "model": "demo-model",
        }), encoding="utf-8")

        async def fake_completion(config, messages, tools, transport=None):
            fake_completion.calls += 1
            if fake_completion.calls == 1:
                return {
                    "content": "",
                    "tool_calls": [{
                        "id": "call_health",
                        "name": "call_app_api",
                        "arguments": {"path": "/api/health"},
                    }],
                }
            tool = next(item for item in messages if item["role"] == "tool")
            self.assertIn('"ok": true', tool["content"])
            self.assertNotIn(SECRET, tool["content"])
            return {"content": "The app is up.", "tool_calls": []}

        fake_completion.calls = 0
        with patch("api.services.chat_service.request_completion", fake_completion):
            response = self.client.post("/api/chat/messages", json={
                "messages": [{"role": "user", "content": "Is the app up?"}],
            })

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"reply": "The app is up."})
        self.assertNotIn(SECRET, response.text)
        self.assertEqual(fake_completion.calls, 2)


if __name__ == "__main__":
    unittest.main()
