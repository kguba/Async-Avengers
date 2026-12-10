from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_index_loads_htmx_and_tailwind():
    response = client.get("/")

    assert response.status_code == 200
    assert "Should we apply?" in response.text
    assert "htmx.org@" in response.text
    assert "@tailwindcss/browser@" in response.text


def test_connection_without_key_explains_the_fix(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    response = client.post("/connection")

    assert response.status_code == 200
    assert "No API key found" in response.text
