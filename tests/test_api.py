import os
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

# Use an isolated database for tests before importing the application.
tmp = tempfile.NamedTemporaryFile(delete=False)
tmp.close()
os.environ["DATABASE_PATH"] = tmp.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import app  # noqa: E402


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_create_and_list_complaint():
    payload = {
        "category": "Road / Pothole",
        "location": "Near Pune bus stop",
        "description": "A large pothole is causing trouble for two-wheelers.",
        "language": "en-IN",
    }
    with TestClient(app) as client:
        created = client.post("/api/complaints", json=payload)
        assert created.status_code == 201
        data = created.json()
        assert data["reference_id"].startswith("JM-")
        assert "NOT" in data["notice"]
        listed = client.get("/api/complaints")
        assert listed.status_code == 200
        assert listed.json()["complaints"][0]["reference_id"] == data["reference_id"]



def test_chat_fallback_when_no_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import main
    main.GEMINI_API_KEY = ""
    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "मला रस्त्यावरील खड्ड्याबद्दल तक्रार करायची आहे", "language": "mr-IN", "history": []},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ai_enabled"] is False
        assert data["language"] == "mr-IN"
        assert data["intent"] == "complaint"
        assert data["complaint"]["category"] == "Road / Pothole"


def test_chat_scheme_fallback():
    import main
    main.GEMINI_API_KEY = ""
    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "मला विद्यार्थ्यांसाठी scholarship scheme पाहिजे", "language": "mr-IN", "history": []},
        )
        assert response.status_code == 200
        assert response.json()["intent"] == "scheme"
