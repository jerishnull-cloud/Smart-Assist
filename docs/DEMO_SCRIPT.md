# Internship presentation guide

## Suggested slides

1. **Title:** SmartAssist — A Personal AI Chatbot; your name and internship details.
2. **Problem:** Everyday study, writing and coding questions need a convenient conversational interface.
3. **Objectives:** Natural-language responses, contextual follow-ups and persistent interaction logs.
4. **Technology:** Python, Flask, a pretrained language model API, SQLite and HTML/CSS/JavaScript.
5. **Architecture:** Show the diagram from PROJECT_REPORT.md; explain the browser-to-backend-to-model flow.
6. **Demonstration:** A question, follow-up, saved conversation and export.
7. **Testing and limitations:** Explain what was tested, distinguish demo from live AI, and mention bounded context.
8. **Future work:** User accounts, document retrieval and production deployment.

## Three-minute demonstration

Before presenting, start the server and open http://127.0.0.1:5000 in Chrome or Edge. Check whether the badge says Demo mode or GPT-OSS 20B. Test the microphone and speaker before presenting. Groq Free has separate quotas for speech and chat.

1. Introduce the home screen: “This is SmartAssist, my personal AI chatbot.”
2. Tap the orb and select **Start talking**. Ask “Explain Python lists in one sentence.” Pause, listen to the reply and close voice chat. If the room is noisy, use **Explain code** instead.
3. Use the mic to dictate “Give me an example.” Tap the checkmark, review the transcript and send it. Explain how the previous question gives the follow-up its meaning.
4. Start a new chat and click **Write an email** to draft a mentor email. The app only drafts the text.
5. Refresh the page and use the top-left history button to show that SQLite preserved the messages.
6. Search for **Python**, reopen the chat and try the speaker button under an answer.
7. Switch themes and briefly explain the architecture and known limitations.

If no API key is configured, say: “This is the scripted demonstration mode. Full general-purpose AI responses use the model API when configured.” Do not present the sample replies as model-generated output.

## Common viva questions

**Did you train the AI model?**  
No. The application integrates a pretrained language model through an API. My implementation covers the interface, context handling, database, API integration and error handling.

**How does it remember a conversation?**  
SQLite saves all successful turns. The backend sends the most recent 20 saved messages with the next question.

**Why SQLite?**  
It is built into Python, requires no separate database server, and suits a small local project.

**What happens if the API fails?**  
The interface shows an error, keeps the question available for retry, and does not store an incomplete turn.

**What are the main limitations?**  
Free-tier request and token quotas, internet requirements, possible incorrect answers, limited context, and local-only deployment without user accounts. Paid usage is optional and is not required for the default Groq Free setup.
