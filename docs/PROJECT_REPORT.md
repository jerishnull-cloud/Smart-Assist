# SmartAssist — A Personal AI Chatbot

**Student:** [Your name]  
**Internship organization:** [Organization]  
**Duration:** [Dates]

## Abstract

SmartAssist is a web-based personal assistant that helps users ask questions, understand study topics, draft text and get coding explanations. A Flask backend sends user messages and recent conversation context to a pretrained language model through an API. SQLite stores conversation history and interaction timestamps. A clearly labelled scripted mode makes basic demonstrations possible without API credentials.

## Problem and objectives

Students frequently switch between tools to ask questions, draft messages and organize study work. This project provides a single conversational interface with persistent history. Its objectives are natural-language interaction, contextual follow-up questions, saved interaction logs, a simple interface and clear handling of errors.

## Technologies and NLP approach

- Python and Flask handle HTTP requests and application logic.
- HTML, CSS and JavaScript provide the browser interface.
- SQLite stores conversations and messages.
- The OpenAI-compatible Python SDK connects to Groq's hosted GPT-OSS 20B model using Chat Completions. Groq Free provides usage subject to request and token quotas. Optional paid OpenAI support uses the Responses API only when explicitly configured.
- Waitress serves the application locally without Flask's debug server.

The language model performs natural-language understanding and generation. The application does not train a model, fine-tune a Transformer, use NLTK or implement semantic FAQ retrieval. Context is implemented by passing up to 20 previous messages with each new question. Full logs remain in SQLite, while older context may be omitted from the next AI request.

## Architecture

```mermaid
flowchart LR
    U[User] --> B[Browser interface]
    B --> F[Flask API]
    F <--> D[(SQLite history)]
    F --> C[Recent conversation context]
    C --> M[Pretrained model API or scripted demo]
    M --> F
    F --> B
    B -->|Voice clip| T[Flask transcription route]
    T <--> W[Groq Whisper Large V3 Turbo]
    T -->|Transcript| B
    B -->|Read reply aloud| S[Browser speech synthesis]
```

## Modules

1. **Chat interface:** input, messages, code blocks, loading state and error notices.
2. **Conversation manager:** create, list, search by title, open, export and delete chats.
3. **Response adapter:** select the live model when configured, otherwise a scripted demo.
4. **Context manager:** retrieve recent messages in chronological order.
5. **Interaction logger:** save each successful question/answer pair and UTC timestamps.
6. **Voice assistant** — The browser captures a short microphone recording. Flask sends the clip to Groq Whisper for transcription when Groq is configured. Dictation places the transcript in the editor for review. Voice chat submits the question after a pause and uses browser speech synthesis to play the response. SQLite stores text turns only. Voice availability depends on microphone permission, browser support, installed voices and provider quotas.

## Database design

| Table | Fields | Purpose |
| --- | --- | --- |
| chats | id, owner, title, created_at, updated_at | Browser-session ownership and conversation metadata |
| messages | id, chat_id, role, content, created_at | Ordered interaction logs |

The message table references the chat table with cascading deletion. Queries use bound parameters. A signed browser cookie holds an anonymous owner identifier; only matching conversations can be accessed.

## API endpoints

| Method | Path | Function |
| --- | --- | --- |
| GET | /api/status | Report configured mode |
| GET / POST | /api/chats | List / create conversations |
| GET / DELETE | /api/chats/:id | Read / remove an owned conversation |
| POST | /api/chats/:id/messages | Generate and save a question/answer turn |
| POST | /api/transcribe | Convert a Groq voice recording of up to 3 MB into text without creating a chat turn |

## Validation plan

Automated integration tests cover contextual follow-ups, persistence, cascading deletion, session isolation, invalid input, mutation-header protection, bounded context and provider failure recovery. The API provider is replaced in tests so they are reproducible and do not incur charges. Browser checks should cover responsive layout, chat navigation, export, copy, theme switching and error notices. Live model quality and account configuration must be assessed separately with a real API key; do not claim model accuracy from scripted tests.

## Limitations

The live mode requires internet connectivity, a provider API key, model access and available quota. Groq Free has request and token limits; the application does not guarantee unlimited free access or verify the account's billing plan. Responses may be inaccurate and do not include live web research. Context is bounded, so old details can be forgotten. SQLite logs are not encrypted. The app has anonymous browser sessions rather than login accounts, and is intended for local use. Demo mode only supports a few scripted examples. The server currently permits one generation at a time.

## Future scope

Add authenticated accounts, optional local-model support, document retrieval, streaming responses, a measured evaluation dataset and production deployment controls. These are future improvements, not current features.

## Conclusion

The project demonstrates how a web interface, a pretrained NLP model and a relational database can work together to deliver a contextual personal chatbot. It separates conversation management from model inference and provides a practical foundation for further development.

## References

- [Flask documentation](https://flask.palletsprojects.com/)
- [Python sqlite3 documentation](https://docs.python.org/3/library/sqlite3.html)
- [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart)
- [Groq models](https://console.groq.com/docs/models)
- [Groq speech to text](https://console.groq.com/docs/speech-to-text)
- [Groq free-tier limits](https://console.groq.com/docs/rate-limits)
