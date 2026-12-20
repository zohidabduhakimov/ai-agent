import http.cookiejar
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from app import config as app_config
from app.agent import AgentEngine
from app.config import AppSettings
from app.main import AppContainer, create_server
from tests.test_agent import FakeToolProvider


class ApiIntegrationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.settings = AppSettings(
            provider="gemini",
            model="gemini-3.5-flash-lite",
            gemini_api_key="secret-test-key",
            sandbox_dir=Path(self._tmp.name),
            data_dir=Path(self._tmp.name),
        )
        engine = AgentEngine(self.settings, provider=FakeToolProvider())
        container = AppContainer(settings=self.settings, engine=engine)
        self.server, _ = create_server("127.0.0.1", 0, container=container)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def _request(self, method: str, path: str, body: dict | None = None, opener=None) -> tuple[int, str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        do_open = opener.open if opener is not None else urllib.request.urlopen
        try:
            with do_open(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode("utf-8")

    def test_static_and_config_never_leaks_api_keys(self) -> None:
        status, html = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("AI Agent", html)

        m_status, manifest = self._request("GET", "/static/manifest.webmanifest")
        self.assertEqual(m_status, 200)
        self.assertIn("Abduhakimov Zohidjon", manifest)

        icon_status, icon_svg = self._request("GET", "/static/icon.svg")
        self.assertEqual(icon_status, 200)
        self.assertIn("<svg", icon_svg)

        bad_status, _ = self._request("GET", "/static/../app/config.py")
        self.assertEqual(bad_status, 404)

        cfg_status, cfg_raw = self._request("GET", "/api/config")
        self.assertEqual(cfg_status, 200)
        self.assertNotIn("secret-test-key", cfg_raw)
        cfg = json.loads(cfg_raw)
        self.assertTrue(cfg["has_gemini_key"])
        self.assertEqual(cfg["agent_owner"], "Abduhakimov Zohidjon")
        self.assertEqual(cfg["temperature"], 0.7)
        self.assertEqual(len(cfg["uzbek_voices"]), 6)

        with patch("app.main.synthesize_uzbek_speech", return_value=b"RIFF" + b"\x00" * 50) as mock_tts:
            tts_req = urllib.request.Request(
                f"{self.base_url}/api/tts",
                data=json.dumps({"text": "Salom dunyo", "voice": "madina"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(tts_req, timeout=5) as tts_resp:
                self.assertEqual(tts_resp.status, 200)
                self.assertEqual(tts_resp.headers.get("Content-Type"), "audio/wav")
                self.assertTrue(tts_resp.read().startswith(b"RIFF"))
            mock_tts.assert_called_once()

        bad_tts_status, _ = self._request("POST", "/api/tts", {"text": "Salom", "voice": "bad_voice"})
        self.assertEqual(bad_tts_status, 400)

    def test_chat_and_session_lifecycle(self) -> None:
        status, raw = self._request("POST", "/api/chat", {"message": "12 * 12 nechchi?"})
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["reply"], "12 ning kvadrati 144 ga teng.")
        self.assertIn("elapsed_ms", payload)
        self.assertIn("usage", payload)
        sid = payload["session_id"]

        bad_att_status, _ = self._request(
            "POST",
            "/api/chat",
            {"message": "hi", "attachments": [{"kind": "image", "mime_type": "image/svg+xml", "data": "abc"}]},
        )
        self.assertEqual(bad_att_status, 400)

        # Truncate and regenerate
        regen_status, _ = self._request(
            "POST",
            "/api/chat",
            {"message": "qayta", "session_id": sid, "truncate_to": 0},
        )
        self.assertEqual(regen_status, 200)
        _, sess_raw = self._request("GET", f"/api/sessions/{sid}")
        self.assertEqual(len(json.loads(sess_raw)["history"]), 2)

        list_status, list_raw = self._request("GET", "/api/sessions")
        self.assertEqual(list_status, 200)
        sessions = json.loads(list_raw)["sessions"]
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], sid)

        del_status, _ = self._request("DELETE", f"/api/sessions/{sid}")
        self.assertEqual(del_status, 200)

        get_status, _ = self._request("GET", f"/api/sessions/{sid}")
        self.assertEqual(get_status, 404)

    def test_chat_stream_sse_events(self) -> None:
        status, raw_sse = self._request("POST", "/api/chat/stream", {"message": "12 * 12 nechchi?"})
        self.assertEqual(status, 200)
        self.assertIn("event: tool_start", raw_sse)
        self.assertIn("event: tool_result", raw_sse)
        self.assertIn("event: done", raw_sse)
        self.assertIn("144", raw_sse)

    def test_config_update_and_missing_key_error_handling(self) -> None:
        env_file = Path(self._tmp.name) / ".env"
        with patch.object(app_config, "ENV_PATH", env_file), patch.dict("os.environ", {}, clear=True):
            status, raw = self._request(
                "POST",
                "/api/config",
                {
                    "provider": "openai_compatible",
                    "model": "llama3.1",
                    "openai_base_url": "http://localhost:11434/v1",
                    "agent_owner": "Abduhakimov Zohidjon",
                    "temperature": 0.4,
                    "custom_instructions": "Qisqa yoz",
                },
            )
            self.assertEqual(status, 200)
            cfg = json.loads(raw)
            self.assertEqual(cfg["provider"], "openai_compatible")
            self.assertEqual(cfg["model"], "llama3.1")
            self.assertEqual(cfg["openai_base_url"], "http://localhost:11434/v1")
            self.assertEqual(cfg["temperature"], 0.4)
            self.assertEqual(cfg["custom_instructions"], "Qisqa yoz")

            bad_status, _ = self._request("POST", "/api/config", {"provider": "invalid"})
            self.assertEqual(bad_status, 400)

            bad_temp, _ = self._request("POST", "/api/config", {"temperature": 9.9})
            self.assertEqual(bad_temp, 400)

            self._request("POST", "/api/config", {"provider": "gemini", "model": "gemini-3.5-flash-lite"})
            stream_status, raw_sse = self._request("POST", "/api/chat/stream", {"message": "salom"})
            self.assertEqual(stream_status, 200)
            self.assertIn("event: error", raw_sse)
            self.assertIn("config_error", raw_sse)


class ApiAuthSecurityTestCase(unittest.TestCase):
    def test_auth_login_cookie_protects_endpoints_and_allows_authenticated_user(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(
                provider="gemini",
                model="gemini-3.5-flash-lite",
                gemini_api_key="secret-test-key",
                auth_username="admin",
                auth_password="strong-password",
                auth_secret="test-secret",
                sandbox_dir=Path(tmp),
                data_dir=Path(tmp),
            )
            engine = AgentEngine(settings, provider=FakeToolProvider())
            container = AppContainer(settings=settings, engine=engine)
            server, _ = create_server("127.0.0.1", 0, container=container)
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                jar = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

                def req(method: str, path: str, body: dict | None = None) -> tuple[int, str]:
                    data = json.dumps(body).encode("utf-8") if body is not None else None
                    headers = {"Content-Type": "application/json"} if body is not None else {}
                    r = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
                    try:
                        with opener.open(r, timeout=5) as resp:
                            return resp.status, resp.read().decode("utf-8")
                    except urllib.error.HTTPError as exc:
                        with exc:
                            return exc.code, exc.read().decode("utf-8")

                self.assertEqual(req("GET", "/api/health")[0], 200)
                self.assertEqual(req("GET", "/api/config")[0], 401)
                self.assertEqual(req("POST", "/api/chat", {"message": "salom"})[0], 401)

                bad_login, _ = req("POST", "/api/auth/login", {"username": "admin", "password": "wrong"})
                self.assertEqual(bad_login, 401)

                ok_login, _ = req("POST", "/api/auth/login", {"username": "admin", "password": "strong-password"})
                self.assertEqual(ok_login, 200)

                cfg_status, _ = req("GET", "/api/config")
                self.assertEqual(cfg_status, 200)
                chat_status, chat_raw = req("POST", "/api/chat", {"message": "12 * 12?"})
                self.assertEqual(chat_status, 200)
                self.assertIn("144", chat_raw)

                self.assertEqual(req("POST", "/api/auth/logout", {})[0], 200)
                self.assertEqual(req("GET", "/api/config")[0], 401)
            finally:
                server.shutdown()
                server.server_close()

    def test_public_bind_without_auth_password_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(
                host="0.0.0.0",
                port=0,
                auth_password="",
                sandbox_dir=Path(tmp),
                data_dir=Path(tmp),
            )
            container = AppContainer(settings=settings)
            server, _ = create_server("127.0.0.1", 0, container=container)
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(f"{base_url}/api/config", method="GET")
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=5)
                with ctx.exception:
                    self.assertEqual(ctx.exception.code, 503)
            finally:
                server.shutdown()
                server.server_close()

    def test_public_chat_mode_restricts_tools_and_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = AppSettings(
                host="0.0.0.0",
                port=0,
                gemini_api_key="secret-key",
                public_chat_mode=True,
                sandbox_dir=Path(tmp),
                data_dir=Path(tmp),
            )
            engine = AgentEngine(settings, provider=FakeToolProvider())
            container = AppContainer(settings=settings, engine=engine)
            server, _ = create_server("127.0.0.1", 0, container=container)
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urllib.request.urlopen(f"{base_url}/api/tools", timeout=5) as resp:
                    tools_data = json.loads(resp.read().decode("utf-8"))
                tool_names = {t["name"] for t in tools_data["tools"]}
                self.assertEqual(
                    tool_names,
                    {
                        "calculate",
                        "get_current_datetime",
                        "web_search",
                        "generate_image",
                        "remove_image_background",
                        "adapt_uploaded_image",
                    },
                )
                self.assertNotIn("run_python", tool_names)

                with urllib.request.urlopen(f"{base_url}/api/sessions", timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["sessions"], [])

                cfg_req = urllib.request.Request(
                    f"{base_url}/api/config",
                    data=b'{"model":"x"}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(cfg_req, timeout=5)
                with ctx.exception:
                    self.assertEqual(ctx.exception.code, 403)

                chat_req = urllib.request.Request(
                    f"{base_url}/api/chat",
                    data=b'{"message":"12 * 12?", "canvas_context": {"language": "html", "content": "<h1>Hi</h1>"}, "history_fallback": [{"role": "user", "text": "Oldin gap"}]}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(chat_req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    chat_res = resp.read().decode("utf-8")
                    self.assertIn("144", chat_res)
                    self.assertIn('"sources"', chat_res)
                    self.assertIn('"images"', chat_res)
                    self.assertIn('"client_actions"', chat_res)

                bad_hist_req = urllib.request.Request(
                    f"{base_url}/api/chat",
                    data=b'{"message":"hi", "history_fallback": "bad"}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as bad_hist_ctx:
                    urllib.request.urlopen(bad_hist_req, timeout=5)
                with bad_hist_ctx.exception:
                    self.assertEqual(bad_hist_ctx.exception.code, 400)

                img_dir = settings.generated_images_dir
                img_dir.mkdir(parents=True, exist_ok=True)
                sample_png = b"\x89PNG\r\n\x1a\n" + b"z" * 300
                (img_dir / "img_0123456789abcdef0123.png").write_bytes(sample_png)
                with urllib.request.urlopen(f"{base_url}/api/images/img_0123456789abcdef0123.png", timeout=5) as img_resp:
                    self.assertEqual(img_resp.status, 200)
                    self.assertEqual(img_resp.headers.get("Content-Type"), "image/png")
                    self.assertEqual(img_resp.read(), sample_png)

                head_req = urllib.request.Request(
                    f"{base_url}/api/images/img_0123456789abcdef0123.png",
                    method="HEAD",
                )
                with urllib.request.urlopen(head_req, timeout=5) as head_resp:
                    self.assertEqual(head_resp.status, 200)
                    self.assertEqual(head_resp.headers.get("Content-Type"), "image/png")
                    self.assertEqual(head_resp.headers.get("Content-Length"), str(len(sample_png)))

                for bad_path in ("/api/images/not_valid.png", "/api/images/../agent.db"):
                    with self.assertRaises(urllib.error.HTTPError) as bad_ctx:
                        urllib.request.urlopen(f"{base_url}{bad_path}", timeout=5)
                    with bad_ctx.exception:
                        self.assertEqual(bad_ctx.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
