# JanMitra AI — Conversational Civic & Government Assistant

**Aapki Awaaz, Sarkari Kaam Aasaan.**

JanMitra is a voice-first prototype for natural conversations about civic complaints, government schemes and public services. It supports English, Hindi and Marathi interface/voice settings. With a Gemini API key configured on the server, it can hold context-aware conversations and use Google Search grounding for current information.

## What this version does

- Natural conversational chat through the Gemini API (server-side; API key is never sent to the browser).
- Selected-language voice input/output using browser speech recognition and speech synthesis.
- Conversation history for follow-up questions.
- Complaint information collection and AI-generated complaint draft review.
- Explicit user confirmation before saving a local JanMitra demo complaint.
- Recent demo complaint history in SQLite.
- AI-assisted government scheme/policy questions with Google Search grounding enabled in the Gemini request.
- A small allowlist of known official Maharashtra/central government starting-point URLs.

## Important limitations — read before demo

- **Government form automation is not implemented yet.** This version does not automatically open, fill or submit government portal forms.
- **No official complaint is submitted.** Saving creates a local JanMitra demo record and a `JM-...` demo reference, not a government complaint number.
- **Automatic ongoing website monitoring/notifications are not implemented yet.** Scheme/policy answers are generated when the user asks; check the linked official notice for final/current details.
- Gemini Search grounding availability depends on model/API access, quota, network and current Google API behavior. If the provider returns an error, the app reports that rather than pretending to have searched.
- Browser speech recognition/synthesis support and language quality vary by browser/device. Latest Chrome is recommended.
- Never ask users to share Aadhaar numbers, passwords, OTPs or bank credentials in chat. Login, OTP and CAPTCHA must remain under the citizen's control.

## Configure Gemini

1. Create a Gemini API key in Google AI Studio.
2. Copy `.env.example` to `.env`.
3. Add your key to `GEMINI_API_KEY` in `.env`.
4. Keep `.env` private and never commit it to GitHub.

Without a key, the application still starts and provides a basic fallback response. Full natural AI conversation requires a valid key, available model access and quota.

## Run locally (Windows PowerShell)

```powershell
cd janmitra-ai
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000 in Chrome and allow microphone access.

## Run with Docker

Docker Desktop must be running. Docker Compose reads values from a local `.env` file.

```powershell
cd janmitra-ai
docker compose up --build
```

Open http://localhost:8000. The app starts even if `GEMINI_API_KEY` is blank. SQLite data is stored in the named Docker volume `janmitra_data`.

## API

- `GET /api/health` — health and AI configuration status
- `POST /api/chat` — conversational assistant; accepts message, selected language and recent chat history
- `POST /api/complaints` — validate and save a local demo complaint
- `GET /api/complaints` — list the latest 20 local demo complaints

API documentation: http://localhost:8000/docs

## Test

```powershell
pytest -q
```

## Next development milestones

1. Test Gemini conversations in English, Hindi and Marathi.
2. Add trusted official-source search with source cards and freshness dates.
3. Implement one carefully selected government portal workflow with Playwright only where the portal permits automation.
4. Add scheduled checks of selected official notices and opt-in notifications.
5. Add real official submission only through permitted portal integrations, with a final user review and explicit confirmation.
