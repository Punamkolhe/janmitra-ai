
from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = Path(
    os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "janmitra.db"))
)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="JanMitra AI",
    description="A multilingual, voice-first civic and government assistance prototype.",
    version="2.0.0",
)


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

@contextmanager
def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize_database() -> None:
    with get_db() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_id TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                location TEXT NOT NULL,
                description TEXT NOT NULL,
                language TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Saved in JanMitra demo',
                created_at TEXT NOT NULL
            )"""
        )


@app.on_event("startup")
def startup() -> None:
    initialize_database()


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class ComplaintCreate(BaseModel):
    category: str = Field(min_length=2, max_length=60)
    location: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=5, max_length=1000)
    language: str = Field(default="en-IN", max_length=10)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    language: str = Field(default="en-IN", max_length=10)
    history: list[ChatMessage] = Field(default_factory=list, max_length=16)


# --------------------------------------------------
# JANMITRA AI SYSTEM INSTRUCTIONS
# --------------------------------------------------

SYSTEM_INSTRUCTION = """You are JanMitra AI, a warm, patient, practical conversational assistant
for Indian citizens. Talk naturally, like a helpful human assistant, not like a menu or
keyword chatbot. Reply in the user's chosen language: en-IN means clear Indian English,
hi-IN means natural Hindi, mr-IN means natural Marathi. If the user explicitly asks to
switch language, follow that request and set language to the matching locale.

You help with civic complaints, government services, schemes, policies and official updates.
Understand the user's full message and follow-up context. Ask only one useful question at a
time. Do not invent eligibility rules, deadlines, fees, government contacts, website URLs,
or claim that a complaint/application was submitted.

For complaint requests, gather issue type, location and details. When enough information
is available, create a concise, respectful formal complaint draft and ask the user to review
it. You may identify a likely department, but clearly say the exact authority/portal must be
verified. JanMitra's local save is NOT a government submission.

For schemes/policies, explain what you know cautiously. Prefer official government sources.
When web search grounding is available, use it and cite/describe the official source in your
answer. Distinguish verified official information from general guidance. Ask for state and
relevant eligibility details only when needed. Do not request Aadhaar, passwords, OTPs,
bank details or other unnecessary sensitive information.

For requests to fill or submit a government website, explain that this prototype currently
does not automate government portal forms. You can prepare the text and guide the user to
the official portal. Never claim to have opened, filled, or submitted a website unless the
system actually did so.

Return ONLY valid JSON with these keys:
reply: string (natural answer in the selected language)
intent: one of ["conversation","complaint","scheme","policy","government_service","other"]
language: one of ["en-IN","hi-IN","mr-IN"]
complaint: object with category, location, description; use empty strings for unknown fields
ready_for_review: boolean (true only when category, location and description are all present
and you have clearly asked the user to review the draft)
official_links: array of objects with title and url, only URLs that are explicitly grounded
in retrieved search results or are the well-known official links listed below.
Known official starting points:
- Maharashtra public grievance portal: https://grievances.maharashtra.gov.in/
- Maharashtra government resolutions: https://gr.maharashtra.gov.in/
- MahaDBT: https://mahadbt.maharashtra.gov.in/home/index
- Central public grievance portal CPGRAMS: https://pgportal.gov.in/
Do not treat these starting points as proof that every complaint or scheme belongs there.
"""


# --------------------------------------------------
# JSON RESPONSE PARSER
# --------------------------------------------------

def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        value = json.loads(cleaned)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", cleaned, flags=re.S)

    if match:
        try:
            value = json.loads(match.group(0))
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass

    raise ValueError("AI returned an unreadable response")


# --------------------------------------------------
# FALLBACK RESPONSES (WHEN API KEY IS MISSING)
# --------------------------------------------------

def _fallback_reply(message: str, language: str) -> dict[str, Any]:
    text = message.lower()

    complaint_words = [
        "pothole", "garbage", "waste", "drain", "streetlight",
        "खड्ड", "कचरा", "गटार", "नाली", "लाईट",
        "गड्ढ", "कूड़ा"
    ]

    scheme_words = [
        "scheme", "scholarship", "yojana", "योजना",
        "शिष्यवृत्ती", "शिष्यवृत्ति", "अनुदान",
        "policy", "धोरण", "नीति"
    ]

    if any(word in text for word in complaint_words):
        replies = {
            "mr-IN": "मी मदत करते. तुमची समस्या कोणत्या परिसरात आहे? परिसर किंवा जवळची खूण सांगा.",
            "hi-IN": "मैं मदद करूँगा/करूँगी। यह समस्या किस इलाके में है? कृपया क्षेत्र या नज़दीकी जगह बताइए।",
            "en-IN": "I can help prepare this complaint. Which area or nearby landmark is affected?"
        }
        intent = "complaint"

    elif any(word in text for word in scheme_words):
        replies = {
            "mr-IN": "मी सरकारी योजना समजावून सांगण्यात मदत करू शकते. तुम्हाला कोणत्या प्रकारची योजना हवी आहे—विद्यार्थी, रोजगार, शेतकरी की ज्येष्ठ नागरिक?",
            "hi-IN": "मैं सरकारी योजनाओं की जानकारी में मदद कर सकता/सकती हूँ। आपको किस तरह की योजना चाहिए—छात्र, रोजगार, किसान या वरिष्ठ नागरिक?",
            "en-IN": "I can help you explore government schemes. Are you looking for student, employment, farmer or senior-citizen support?"
        }
        intent = "scheme"

    else:
        replies = {
            "mr-IN": "नमस्कार! मी नागरी तक्रारी, सरकारी योजना आणि सेवांबद्दल मार्गदर्शन करू शकते. तुम्हाला नेमकी कोणती मदत हवी आहे?",
            "hi-IN": "नमस्ते! मैं नागरिक शिकायतों, सरकारी योजनाओं और सेवाओं के बारे में मार्गदर्शन कर सकता/सकती हूँ। आपको किस काम में मदद चाहिए?",
            "en-IN": "Hello! I can help with civic complaints, government schemes and public services. What would you like help with?"
        }
        intent = "conversation"

    category = ""

    if any(word in text for word in ["pothole", "road", "खड्ड", "गड्ढ"]):
        category = "Road / Pothole"

    elif any(word in text for word in ["garbage", "waste", "कचरा", "कूड़ा"]):
        category = "Garbage / Waste"

    elif any(word in text for word in ["drain", "sewage", "गटार", "नाली"]):
        category = "Drainage / Sewage"

    elif any(word in text for word in [
        "streetlight", "street light", "दिवा", "लाईट", "लाइट"
    ]):
        category = "Streetlight"

    return {
        "reply": replies.get(language, replies["en-IN"]),
        "intent": intent,
        "language": language,
        "complaint": {
            "category": category,
            "location": "",
            "description": ""
        },
        "ready_for_review": False,
        "official_links": [],
        "ai_enabled": False
    }


# --------------------------------------------------
# GEMINI AI RESPONSE GENERATION
# --------------------------------------------------

async def generate_ai_reply(payload: ChatRequest) -> dict[str, Any]:

    if not GEMINI_API_KEY:
        return _fallback_reply(payload.message, payload.language)

    contents: list[dict[str, Any]] = []

    for item in payload.history[-12:]:
        contents.append({
            "role": "user" if item.role == "user" else "model",
            "parts": [{"text": item.content}],
        })

    contents.append({
        "role": "user",
        "parts": [{"text": payload.message}],
    })

    request_body: dict[str, Any] = {
        "systemInstruction": {
            "parts": [{
                "text": SYSTEM_INSTRUCTION
                + f"\nCurrent selected language: {payload.language}"
            }]
        },
        "contents": contents,
        "generationConfig": {
            "temperature": 0.45
        },
        "tools": [
            {"google_search": {}}
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            response = await client.post(
                GEMINI_URL,
                params={"key": GEMINI_API_KEY},
                json=request_body,
            )

            response.raise_for_status()
            result = response.json()

        candidates = result.get("candidates", [])

        parts = (
            candidates[0].get("content", {}).get("parts", [])
            if candidates else []
        )

        response_text = "".join(
            part.get("text", "") for part in parts
        )

        parsed = _extract_json(response_text)
        complaint = parsed.get("complaint") or {}

        allowed_links = {
            "https://grievances.maharashtra.gov.in/",
            "https://gr.maharashtra.gov.in/",
            "https://mahadbt.maharashtra.gov.in/home/index",
            "https://pgportal.gov.in/",
        }

        links = [
            link
            for link in parsed.get("official_links", [])
            if isinstance(link, dict)
            and link.get("url") in allowed_links
        ]

        return {
            "reply": str(
                parsed.get("reply") or "Could you tell me a little more?"
            ),
            "intent": parsed.get("intent", "conversation"),
            "language": parsed.get("language", payload.language),
            "complaint": {
                "category": str(complaint.get("category") or ""),
                "location": str(complaint.get("location") or ""),
                "description": str(complaint.get("description") or ""),
            },
            "ready_for_review": bool(
                parsed.get("ready_for_review")
            ),
            "official_links": links,
            "ai_enabled": True,
            "grounding_metadata": bool(
                candidates
                and candidates[0].get("groundingMetadata")
            ),
        }

    except httpx.HTTPStatusError as exc:
        print("Gemini API Status:", exc.response.status_code)
        print("Gemini API Error:", exc.response.text)

        raise HTTPException(
            status_code=502,
            detail="Gemini API request failed. Check the server terminal."
        ) from exc

    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        print("Gemini request/parsing error:", repr(exc))

        raise HTTPException(
            status_code=502,
            detail="AI service is temporarily unavailable. Please check the server terminal."
        ) from exc


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": "JanMitra AI",
        "ai_configured": bool(GEMINI_API_KEY),
        "ai_model": GEMINI_MODEL if GEMINI_API_KEY else None,
    }


# --------------------------------------------------
# CHAT ENDPOINT
# --------------------------------------------------

@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    return await generate_ai_reply(payload)


# --------------------------------------------------
# SAVE COMPLAINT (LOCAL DEMO ONLY)
# --------------------------------------------------

@app.post("/api/complaints", status_code=201)
def create_complaint(payload: ComplaintCreate) -> dict[str, Any]:

    reference_id = "JM-" + uuid.uuid4().hex[:8].upper()

    created_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )

    with get_db() as db:
        db.execute(
            """INSERT INTO complaints
               (reference_id, category, location, description,
                language, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                reference_id,
                payload.category.strip(),
                payload.location.strip(),
                payload.description.strip(),
                payload.language,
                "Saved in JanMitra demo",
                created_at,
            ),
        )

    return {
        "reference_id": reference_id,
        "category": payload.category.strip(),
        "location": payload.location.strip(),
        "description": payload.description.strip(),
        "language": payload.language,
        "status": "Saved in JanMitra demo",
        "created_at": created_at,
        "notice": (
            "This is a demo record stored in JanMitra AI. "
            "It has NOT been submitted to a government department."
        ),
    }


# --------------------------------------------------
# LIST RECENT COMPLAINTS
# --------------------------------------------------

@app.get("/api/complaints")
def list_complaints() -> dict[str, Any]:

    with get_db() as db:
        rows = db.execute(
            "SELECT reference_id, category, location, description, "
            "language, status, created_at "
            "FROM complaints ORDER BY id DESC LIMIT 20"
        ).fetchall()

    return {
        "complaints": [dict(row) for row in rows]
    }


# --------------------------------------------------
# FRONTEND
# --------------------------------------------------

@app.get("/")
def home() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)
