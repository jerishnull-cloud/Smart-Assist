import tempfile
from contextlib import closing
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path
from app import create_app, demo_reply

HEADERS = {"X-SmartAssist": "1"}


class SmartAssistTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        (Path(self.temp.name) / ".env").write_text("AI_PROVIDER=openai\n", encoding="utf-8")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-only",
            "DATABASE": str(Path(self.temp.name) / "test.db"),
            "API_SETTINGS_FILE": str(Path(self.temp.name) / ".env"), "REPLY_FUNCTION": demo_reply})
        self.client = self.app.test_client()
        self.chat_id = self.client.post("/api/chats", headers=HEADERS).json["id"]

    def tearDown(self):
        self.temp.cleanup()

    def send(self, text):
        return self.client.post(f"/api/chats/{self.chat_id}/messages", json={"message": text}, headers=HEADERS)

    def test_context_history_and_delete(self):
        self.assertEqual(self.send("Explain Python lists").status_code, 200)
        reply = self.send("Give me an example")
        self.assertIn('fruits =', reply.json["answer"])
        saved = self.client.get(f"/api/chats/{self.chat_id}").json
        self.assertEqual(len(saved["messages"]), 4)
        self.assertEqual(saved["chat"]["title"], "Explain Python lists")
        # A new request with the same browser cookie sees saved messages.
        self.assertEqual(len(self.client.get(f"/api/chats/{self.chat_id}").json["messages"]), 4)
        self.assertEqual(self.client.delete(f"/api/chats/{self.chat_id}", headers=HEADERS).status_code, 200)
        self.assertEqual(self.client.get(f"/api/chats/{self.chat_id}").status_code, 404)
        with self.app.app_context():
            import sqlite3
            with closing(sqlite3.connect(self.app.config["DATABASE"])) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 0)

    def test_browser_session_isolation(self):
        other = self.app.test_client()
        self.assertEqual(other.get("/api/chats").json["chats"], [])
        self.assertEqual(other.get(f"/api/chats/{self.chat_id}").status_code, 404)
        self.assertEqual(other.delete(f"/api/chats/{self.chat_id}", headers=HEADERS).status_code, 404)
        self.assertEqual(other.post(f"/api/chats/{self.chat_id}/messages", json={"message": "hi"}, headers=HEADERS).status_code, 404)

    def test_validation_and_cross_site_guard(self):
        for value in ["", "   ", "x" * 4001, 123, None]:
            self.assertEqual(self.send(value).status_code, 400)
        self.assertEqual(self.client.post("/api/chats").status_code, 403)
        self.assertEqual(self.client.post(f"/api/chats/{self.chat_id}/messages", json=[], headers=HEADERS).status_code, 400)
        self.assertEqual(self.client.get(f"/api/chats/{self.chat_id}").json["messages"], [])

    def test_provider_failure_does_not_save_partial_turn(self):
        def fail(_context):
            raise RuntimeError("secret provider error")
        self.app.config["REPLY_FUNCTION"] = fail
        result = self.send("hello")
        self.assertEqual(result.status_code, 502)
        self.assertNotIn("secret provider error", result.get_data(as_text=True))
        self.assertEqual(self.client.get(f"/api/chats/{self.chat_id}").json["messages"], [])
        self.app.config["REPLY_FUNCTION"] = demo_reply
        self.assertEqual(self.send("hello").status_code, 200)

    def test_live_adapter_sends_context_without_provider_storage(self):
        self.app.config.pop("REPLY_FUNCTION")
        client = MagicMock()
        client.responses.create.return_value.output_text = "An AI answer"
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake-test-key", "OPENAI_MODEL": "test-model"}), patch("openai.OpenAI", return_value=client):
            self.assertEqual(self.send("First question").json["answer"], "An AI answer")
            self.assertEqual(self.send("A follow-up").status_code, 200)
        arguments = client.responses.create.call_args.kwargs
        self.assertFalse(arguments["store"])
        self.assertEqual(arguments["model"], "test-model")
        self.assertEqual([m["role"] for m in arguments["input"]], ["user", "assistant", "user"])

    def test_local_key_changes_take_effect_without_restart(self):
        from configure_api import save_settings
        path = Path(self.app.config["API_SETTINGS_FILE"])
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            self.assertEqual(self.client.get("/api/status").json["mode"], "demo")
            save_settings(path, "fake-test-key", "test-model", provider="openai")
            status = self.client.get("/api/status")
            self.assertEqual(status.json, {"mode": "live", "model": "test-model", "provider": "openai"})
            self.assertNotIn("fake-test-key", status.get_data(as_text=True))
            self.app.config.pop("REPLY_FUNCTION")
            client = MagicMock()
            client.responses.create.return_value.output_text = "Configured answer"
            with patch("openai.OpenAI", return_value=client) as factory:
                self.assertEqual(self.send("A general question").json["answer"], "Configured answer")
            self.assertEqual(factory.call_args.kwargs["api_key"], "fake-test-key")
            self.assertEqual(client.responses.create.call_args.kwargs["model"], "test-model")
            path.write_text("OPENAI_API_KEY=\n", encoding="utf-8")
            self.assertEqual(self.client.get("/api/status").json["mode"], "demo")

    def test_groq_adapter_and_provider_key_separation(self):
        from configure_api import save_settings
        path = Path(self.app.config["API_SETTINGS_FILE"])
        path.write_text("AI_PROVIDER=groq\nGROQ_API_KEY=\nOPENAI_API_KEY=fake-paid-key\n", encoding="utf-8")
        self.assertEqual(self.client.get("/api/status").json["mode"], "demo")
        save_settings(path, "fake-groq-key", "openai/gpt-oss-20b")
        self.app.config.pop("REPLY_FUNCTION")
        client = MagicMock()
        client.chat.completions.create.return_value.choices[0].message.content = "Groq answer"
        with patch("openai.OpenAI", return_value=client) as factory:
            self.assertEqual(self.send("A Groq question").json["answer"], "Groq answer")
            self.assertEqual(self.send("Explain further").status_code, 200)
        self.assertEqual(factory.call_args.kwargs["api_key"], "fake-groq-key")
        self.assertEqual(factory.call_args.kwargs["base_url"], "https://api.groq.com/openai/v1")
        arguments = client.chat.completions.create.call_args.kwargs
        self.assertEqual(arguments["model"], "openai/gpt-oss-20b")
        self.assertEqual([m["role"] for m in arguments["messages"]], ["system", "user", "assistant", "user"])
        client.responses.create.assert_not_called()

    def test_groq_quota_error_saves_nothing_and_does_not_fallback(self):
        from configure_api import save_settings
        from openai import RateLimitError
        import httpx
        save_settings(Path(self.app.config["API_SETTINGS_FILE"]), "fake-groq-key", "openai/gpt-oss-20b")
        self.app.config.pop("REPLY_FUNCTION")
        client = MagicMock()
        client.chat.completions.create.side_effect = RateLimitError("private-provider-detail",
            response=httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")), body=None)
        with patch("openai.OpenAI", return_value=client) as factory:
            response = self.send("Question")
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("private-provider-detail", response.get_data(as_text=True))
        self.assertEqual(factory.call_count, 1)
        client.responses.create.assert_not_called()
        self.assertEqual(self.client.get(f"/api/chats/{self.chat_id}").json["messages"], [])

    def test_dictation_is_separate_from_chat_and_uses_groq_only(self):
        from configure_api import save_settings
        path = Path(self.app.config["API_SETTINGS_FILE"])
        save_settings(path, "other-key", "other-model", provider="openai")
        data = b"audio" * 8000  # Larger than the text request limit
        def record():
            return self.client.post("/api/transcribe", data=data,
                                    content_type="audio/webm;codecs=opus", headers=HEADERS)
        with patch("openai.OpenAI") as factory:
            self.assertEqual(record().status_code, 503)
            factory.assert_not_called()
            save_settings(path, "voice-key", "openai/gpt-oss-20b")
            transcribe = factory.return_value.__enter__.return_value.audio.transcriptions.create
            transcribe.return_value.text = "  Why is the sky blue?  "
            self.assertEqual(record().json, {"text": "Why is the sky blue?"})
            self.assertEqual(factory.call_args.kwargs["api_key"], "voice-key")
            self.assertEqual(factory.call_args.kwargs["base_url"], "https://api.groq.com/openai/v1")
            self.assertEqual(transcribe.call_args.kwargs["file"][1], data)
            transcribe.return_value.text = " "
            self.assertEqual(record().status_code, 422)
        self.assertEqual(self.client.get(f"/api/chats/{self.chat_id}").json["messages"], [])

    def test_recording_limits_and_request_guard(self):
        for data, media, headers, expected in [
            (b"abc", "audio/mp4", {}, 403),
            (b"abc", "text/plain", HEADERS, 415),
            (b"", "audio/webm", HEADERS, 400),
            (b"a" * 3_200_000, "audio/ogg", HEADERS, 413),
        ]:
            with self.subTest(expected=expected):
                response = self.client.post("/api/transcribe", data=data, content_type=media, headers=headers)
                self.assertEqual(response.status_code, expected)
        self.assertEqual(self.send("x" * 25_000).status_code, 413)

    def test_context_window_is_bounded_and_html_is_not_rendered_server_side(self):
        seen = []
        def reply(context):
            seen.append(context)
            return "Sample answer"
        self.app.config["REPLY_FUNCTION"] = reply
        for _ in range(12):
            self.assertEqual(self.send("<script>alert(1)</script>").status_code, 200)
        self.assertEqual(len(seen[-1]), 21)
        self.assertEqual(len(self.client.get(f"/api/chats/{self.chat_id}").json["messages"]), 24)
        self.assertIn("frame-ancestors 'none'", self.client.get("/").headers["Content-Security-Policy"])


if __name__ == "__main__":
    unittest.main()
