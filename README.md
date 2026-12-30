# SmartAssist

A personal AI chatbot for learning, coding help, writing and everyday questions. Built as a Python internship project with a Flask backend, SQLite interaction logs, and a responsive HTML/CSS/JavaScript interface.

## Run on Windows

Install Python 3.11 or newer. Open PowerShell in this project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:5000**. If `python` opens the Microsoft Store, try `py` instead or select your installed Python executable. Stop the server with Ctrl+C. No Node.js build is needed.

After setup, you can double-click `start.bat` to start the server and open the browser automatically. Keep its window open while using SmartAssist. If the page says “connection refused”, start the server first and reload the page. If port 5000 is already in use, check whether an existing SmartAssist server is already running before starting another copy.

## Enable real AI answers

1. Create a **Groq Free** account and an API key at [Groq Console](https://console.groq.com/keys). Stay on the Free plan if you want free usage.
2. Double-click `configure-api.bat`. Paste the key into its hidden local prompt and press Enter. The key is saved in `.env` and excluded from Git. This workspace is inside OneDrive, so `.env` may also sync to your OneDrive account. Alternatively, copy `.env.example` to `.env` and edit it locally. Never paste your key into ChatGPT.
3. Press Enter to accept `openai/gpt-oss-20b`, the default model hosted by Groq. Despite the `openai/` model name, this uses your **Groq** key and sends requests to **Groq**, not the paid OpenAI API.
4. Refresh the chat page. With the default Groq model, the badge changes from **Demo mode** to **GPT-OSS 20B**. A successful reply verifies key validity, model access and available quota.

Groq offers a [free tier with request and token limits](https://console.groq.com/docs/rate-limits). Limits and availability can change; your account's Limits page is authoritative. Hitting a quota shows a retry message and never switches to a paid provider. The application cannot determine your billing plan: if you upgrade your Groq account, Groq's paid usage terms apply.

SmartAssist sends the newest 20 saved messages plus the current question to Groq and limits each completion to 2,000 tokens. Long conversations can reach a free token quota sooner. Keys remain on the server. Consult [Groq's data policies](https://console.groq.com/docs/your-data) before sending sensitive information. This app does not browse the web or perform external actions.

Optional paid OpenAI support is retained only when explicitly selected: run `.\.venv\Scripts\python.exe configure_api.py --provider openai`. That stores `AI_PROVIDER=openai` and uses separate `OPENAI_API_KEY` / `OPENAI_MODEL` settings. The default setup stores `AI_PROVIDER=groq`, `GROQ_API_KEY` and `GROQ_MODEL`. Keys are never shared between providers. OpenAI requests use `store=False`; paid API charges apply when that provider is selected.

Without a key the app uses a **scripted demonstration**, not a general AI model. Try “Explain Python lists”, then “Give me an example”, an email draft, or a study plan. Arbitrary questions show an honest setup message.

## Voice assistant

Open [SmartAssist](http://127.0.0.1:5000/) in a browser with microphone access. If the built-in preview blocks the microphone, open the same address in Chrome or Edge on the computer running SmartAssist.

- **Voice chat** — Tap the glowing orb or the waveform button. Choose **Start talking** and allow microphone access. Pause after your question or tap **Finish** to send it. SmartAssist reads the reply aloud. Choose **Ask another question** for a follow-up or close the dialog to return to text.
- **Dictation** — Tap the microphone beside the text box, speak, then tap the checkmark. Edit the words before sending. The × button cancels dictation.
- **Read aloud** — Use the speaker under a reply. Tap the stop button to interrupt playback.

In Groq mode, finished clips go through Flask to [Groq Whisper](https://console.groq.com/docs/speech-to-text) for transcription under your account's voice quota. The app limits each clip to 45 seconds and 3 MB. It saves submitted conversations as text in SQLite and does not keep audio files. In demo mode or with the optional OpenAI chat setting, input uses browser speech recognition where available. Browser speech services may process data remotely. Read-aloud uses the voices available in the browser. You can always use text chat if voice services are unavailable.

## Features

- New conversations, follow-up context, persistent chat history and title search.
- Timestamped user/assistant messages stored in SQLite.
- Code block formatting, response copying, Markdown conversation export and deletion.
- Responsive sidebar, keyboard shortcuts and light/dark themes.
- Input validation, safe text rendering, browser-session isolation and recoverable API errors.

Enter sends a message; Shift+Enter adds a new line; Alt+N starts a conversation. Export and delete apply to the selected conversation. Failed AI requests save neither half of a turn and keep the question in the input for retry.

## Data and deployment

`instance/smartassist.db` stores chats and messages locally as plain text. `instance/session.key` signs the browser session cookie. Both and `.env` are excluded from Git. Clearing browser cookies loses access to that browser's previous chats; deleting the session key invalidates existing sessions. This is browser-session separation, not user-account authentication. Avoid entering sensitive information on shared machines.

The included Waitress server binds to localhost. This version is for personal use and internship demos. Before public deployment, add proper login, HTTPS with secure cookies, rate limits, retention controls and an appropriate production secret. Use persistent storage for SQLite and one server process; the in-process generation lock allows one reply at a time and avoids overlapping turns. It is not designed for a multi-worker deployment.

## Project structure

```text
app.py                 Flask routes, SQLite storage, demo and AI adapters
templates/index.html   Chat interface
static/style.css       Responsive light/dark styles
static/app.js          Chat interactions, voice controls and export
static/voice.js        Recording, pause detection and spoken replies
tests/test_app.py      Integration tests using a temporary database
docs/PROJECT_REPORT.md Internship report and architecture
docs/DEMO_SCRIPT.md    Presentation outline and demo walkthrough
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use a scripted adapter and never make paid API calls. The live API requires your credentials and must be checked separately.
"# Smart-Assist" 
