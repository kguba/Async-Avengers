import pytest
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)

VENDOR_FILES = [
    "/static/vendor/htmx.min.js",
    "/static/vendor/tailwindcss-browser.js",
    "/static/vendor/basecoat.cdn.min.css",
]


def test_index_uses_local_ui_files():
    response = client.get("/")

    assert response.status_code == 200
    assert "Should we apply?" in response.text
    for path in VENDOR_FILES:
        assert path in response.text


@pytest.mark.parametrize("path", VENDOR_FILES)
def test_ui_files_are_served_without_internet(path):
    assert client.get(path).status_code == 200


def test_connection_without_key_explains_the_fix(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    response = client.post("/connection")

    assert response.status_code == 200
    assert "No API key found" in response.text
    assert 'data-variant="destructive"' in response.text
