"""SmartAssist: a personal, local-first internship chatbot."""
import os
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values
from flask import Flask, g, jsonify, render_template, request, session

BASE = Path(__file__).resolve().parent
VOICE_LIMIT = 3 * 1024 * 1024
VOICE_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4",
               "audio/wav": "wav", "audio/x-wav": "wav"}
SYSTEM_PROMPT = """You are SmartAssist, a friendly personal assistant. Help with
studying, coding, writing and everyday questions. Explain clearly and concisely.
Use conversation context for follow-ups. Admit uncertainty. You have no live web
access and cannot perform external actions. Never claim to have sent messages,
set reminders or accessed files. Decline requests to reproduce copyrighted music
or assist cryptanalysis; offer safe alternatives. Do not expose secrets."""


def demo_reply(messages):
    """Small, transparent scripted demo; deliberately not presented as an LLM."""
    text = messages[-1]["content"].lower()
    earlier = " ".join(m["content"].lower() for m in messages[:-1] if m["role"] == "user")
    if "python" in text or ("example" in text and "python" in earlier):
        if "example" in text:
            return 'Here is a Python list example:\n\n```python\nfruits = ["apple", "banana", "mango"]\nprint(fruits[0])  # apple\nfruits.append("orange")\n```\n\nA list stores multiple items. Indexes start at zero, and append adds a new item.'
        return "A Python list stores multiple items in one variable. Lists keep their order, allow duplicates, and can be changed.\n\nFor example, a shopping list can hold several fruit names. Ask me ‘Give me an example’ to try a contextual follow-up."
    if "email" in text:
        return "Subject: Request for Project Feedback\n\nDear [Mentor’s Name],\n\nI have completed the first version of my internship project, SmartAssist. Could you please review it and share your feedback? I would appreciate your suggestions for improvement.\n\nThank you for your guidance.\n\nBest regards,\n[Your Name]\n\nThis is a sample draft; it has not been sent."
    if "plan" in text or "study" in text:
        return "Try this simple study routine:\n\n1. Choose one topic and a clear goal.\n2. Study for 25 minutes without distractions.\n3. Take a 5-minute break.\n4. Practice with a few questions.\n5. Write down what you learned and what to review.\n\nThis is a sample plan from demo mode."
    if text.strip("!?. ") in {"hi", "hello", "hey"}:
        return "Hello! I’m SmartAssist. Try one of the starter prompts to explore this demo. Connect an API key for general AI conversations."
    return "You’re using the built-in demo, which has a few scripted examples rather than general AI answers. Try ‘Explain Python lists’, then ‘Give me an example’; ask for an email draft; or try a study plan.\n\nTo answer your own questions, run configure-api.bat to save your API key privately, then refresh the page."


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=24_000, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Strict", DATABASE=str(BASE / "instance" / "smartassist.db"),
                      API_SETTINGS_FILE=str(BASE / ".env"))
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        secret_path = BASE / "instance" / "session.key"
        secret_path.parent.mkdir(exist_ok=True)
        if not secret_path.exists():
            secret_path.write_text(secrets.token_hex(32), encoding="utf-8")
        app.config["SECRET_KEY"] = secret_path.read_text(encoding="utf-8")
    reply_lock = threading.Lock()

    def api_settings():
        # Read on each request so locally saved keys take effect without a restart.
        settings = dotenv_values(app.config["API_SETTINGS_FILE"])
        provider = (settings.get("AI_PROVIDER", os.getenv("AI_PROVIDER", "groq")) or "groq").strip().lower()
        if provider not in {"groq", "openai"}:
            raise ValueError("Unsupported AI provider")
        prefix, default = ("GROQ", "openai/gpt-oss-20b") if provider == "groq" else ("OPENAI", "gpt-6.1-terra")
        key = (settings.get(f"{prefix}_API_KEY", os.getenv(f"{prefix}_API_KEY", "")) or "").strip()
        model = (settings.get(f"{prefix}_MODEL", os.getenv(f"{prefix}_MODEL", default)) or default).strip()
        return provider, key, model

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    with app.app_context():
        db().executescript("""
        CREATE TABLE IF NOT EXISTS chats (
            id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK(role IN ('user','assistant')),
            content TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS chat_owner ON chats(owner);
        CREATE INDEX IF NOT EXISTS message_chat ON messages(chat_id, id);
        """)

    def owned_chat(chat_id):
        return db().execute("SELECT * FROM chats WHERE id=? AND owner=?",
                            (chat_id, session["owner"])).fetchone()

    @app.before_request
    def prepare_request():
        if "owner" not in session:
            session["owner"] = str(uuid.uuid4())
        if request.path.startswith("/api/") and request.method in {"POST", "DELETE"}:
            if request.headers.get("X-SmartAssist") != "1":
                return jsonify(error="Please send requests from the SmartAssist interface."), 403

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(413)
    def too_large(_error):
        if request.endpoint == "transcribe":
            return jsonify(error="That recording is over 3 MB. Try a shorter question."), 413
        return jsonify(error="Message is too large. Please use at most 4,000 characters."), 413

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        try:
            provider, key, model = api_settings()
        except ValueError:
            return jsonify(error="Unsupported AI provider. Run configure-api.bat to fix the settings."), 503
        return jsonify(mode="live" if key else "demo", model=model if key else "Scripted demo", provider=provider)

    @app.get("/api/chats")
    def chats():
        rows = db().execute("SELECT id,title,created_at,updated_at FROM chats WHERE owner=? ORDER BY updated_at DESC", (session["owner"],))
        return jsonify(chats=[dict(row) for row in rows])

    @app.post("/api/transcribe")
    def transcribe():
        # Read the raw recording in memory. Only a submitted chat turn is logged.
        request.max_content_length = VOICE_LIMIT
        extension = VOICE_TYPES.get(request.mimetype)
        if not extension:
            return jsonify(error="Unsupported recording. Try Chrome or Edge."), 415
        audio = request.get_data(cache=False)
        if not audio:
            return jsonify(error="No audio was recorded. Check your microphone."), 400
        try:
            provider, key, _ = api_settings()
        except ValueError:
            provider, key = None, None
        if provider != "groq" or not key:
            return jsonify(error="Voice transcription needs a Groq key. Check your settings and refresh."), 503

        from openai import OpenAI, APIStatusError, APIConnectionError
        try:
            with OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                        timeout=30, max_retries=0) as client:
                result = client.audio.transcriptions.create(
                    file=(f"question.{extension}", audio, request.mimetype),
                    model="whisper-large-v3-turbo", response_format="json",
                )
            transcript = (result.text or "").strip()
        except APIStatusError as error:
            if error.status_code == 429:
                return jsonify(error="Groq's voice limit was reached. Try again later or type your question."), 429
            if error.status_code in (401, 403):
                return jsonify(error="Groq denied voice access. Check your key and Whisper access."), 502
            return jsonify(error="Groq couldn't transcribe the recording. Try saying it again."), 502
        except APIConnectionError:
            return jsonify(error="Couldn't reach Groq for transcription. Check your connection."), 502
        if not transcript:
            return jsonify(error="I didn't hear any words. Try again closer to the microphone."), 422
        return jsonify(text=transcript)

    @app.post("/api/chats")
    def new_chat():
        chat_id, now = str(uuid.uuid4()), datetime.now(timezone.utc).isoformat()
        db().execute("INSERT INTO chats VALUES (?,?,?,?,?)", (chat_id, session["owner"], "New conversation", now, now))
        db().commit()
        return jsonify(id=chat_id, title="New conversation"), 201

    @app.get("/api/chats/<chat_id>")
    def get_chat(chat_id):
        chat = owned_chat(chat_id)
        if not chat:
            return jsonify(error="Conversation not found."), 404
        rows = db().execute("SELECT id,role,content,created_at FROM messages WHERE chat_id=? ORDER BY id", (chat_id,))
        return jsonify(chat=dict(chat), messages=[dict(row) for row in rows])

    @app.delete("/api/chats/<chat_id>")
    def delete_chat(chat_id):
        if not owned_chat(chat_id):
            return jsonify(error="Conversation not found."), 404
        if not reply_lock.acquire(blocking=False):
            return jsonify(error="A reply is still being generated. Please try again shortly."), 409
        try:
            db().execute("DELETE FROM chats WHERE id=? AND owner=?", (chat_id, session["owner"]))
            db().commit()
        finally:
            reply_lock.release()
        return jsonify(ok=True)

    @app.post("/api/chats/<chat_id>/messages")
    def send_message(chat_id):
        if not owned_chat(chat_id):
            return jsonify(error="Conversation not found."), 404
        payload = request.get_json(silent=True)
        content = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            return jsonify(error="Enter a message between 1 and 4,000 characters."), 400
        if not reply_lock.acquire(blocking=False):
            return jsonify(error="A reply is still being generated. Please try again shortly."), 409
        try:
            if not owned_chat(chat_id):
                return jsonify(error="Conversation not found."), 404
            rows = db().execute("SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 20", (chat_id,)).fetchall()
            context = [dict(row) for row in reversed(rows)]
            context.append({"role": "user", "content": content.strip()})
            try:
                provider, key, model = api_settings()
                if app.config.get("REPLY_FUNCTION"):
                    answer = app.config["REPLY_FUNCTION"](context)
                elif key:
                    from openai import OpenAI
                    if provider == "groq":
                        client = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                                        timeout=45.0, max_retries=0)
                        result = client.chat.completions.create(model=model,
                            messages=[{"role": "system", "content": SYSTEM_PROMPT}, *context],
                            max_completion_tokens=2000)
                        answer = result.choices[0].message.content
                    else:
                        client = OpenAI(api_key=key, base_url="https://api.openai.com/v1", timeout=45.0, max_retries=0)
                        generation_options = {"reasoning": {"effort": "none"}} if model == "gpt-6.1-terra" else {}
                        result = client.responses.create(model=model,
                            instructions=SYSTEM_PROMPT, input=context, max_output_tokens=2000, store=False,
                            **generation_options)
                        answer = result.output_text
                    if not answer:
                        raise ValueError("Empty model response")
                else:
                    answer = demo_reply(context)
            except Exception as error:
                app.logger.warning("AI response failed; no conversation messages saved.")
                if getattr(error, "status_code", None) == 429:
                    return jsonify(error="The AI provider's rate limit or quota was reached. Wait and try again, or check your account's free-tier limits. Your message was not saved."), 429
                if getattr(error, "status_code", None) in {401, 403}:
                    return jsonify(error="The AI provider rejected the key or model access. Run configure-api.bat and use a key from the selected provider. Your message was not saved."), 502
                return jsonify(error="The AI service could not reply. Check your selected provider's API key, model access, quota and connection, then retry. Your message was not saved."), 502
            now = datetime.now(timezone.utc).isoformat()
            db().executemany("INSERT INTO messages(chat_id,role,content,created_at) VALUES (?,?,?,?)",
                [(chat_id, "user", content.strip(), now), (chat_id, "assistant", answer, now)])
            title = " ".join(content.split())[:55] if not rows else owned_chat(chat_id)["title"]
            db().execute("UPDATE chats SET title=?,updated_at=? WHERE id=?", (title, now, chat_id))
            db().commit()
            return jsonify(answer=answer, title=title)
        finally:
            reply_lock.release()

    return app


if __name__ == "__main__":
    import argparse
    import webbrowser
    from waitress import create_server

    parser = argparse.ArgumentParser(description="Run SmartAssist locally.")
    parser.add_argument("--open-browser", action="store_true", help="Open the chat page after the server binds.")
    options = parser.parse_args()
    try:
        server = create_server(create_app(), host="127.0.0.1", port=5000, threads=4)
    except OSError as error:
        print(f"SmartAssist could not start: {error}", flush=True)
        print("Port 5000 may already be in use. If SmartAssist is running, open http://127.0.0.1:5000", flush=True)
        raise SystemExit(1)
    print("SmartAssist is ready: http://127.0.0.1:5000", flush=True)
    print("Keep this server running while using the chat. Press Ctrl+C to stop.", flush=True)
    if options.open_browser:
        webbrowser.open("http://127.0.0.1:5000")
    server.run()
