import io
import json

import pytest

from pipeline import foerderdatenbank

ITEM = {
    "titel": "Hamburg Digital Check",
    "ebene": "Land",
    "bundesland": "Hamburg",
    "traeger": "",
    "kurzfassung": "Antragsberechtigt sind kleine und mittlere Unternehmen.",
    "stichworte": "Digitalisierungsberatung Beratung",
    "wer_gefoerdert": "KMU mit Sitz in Hamburg.",
    "art_der_foerderung": "",
    "zielgruppe": "Unternehmen",
    "foerdergeber": "",
    "foerdersatz": "Zuschuss",
    "foerdergebiet": "",
    "erlaeuterung": "Richtlinie zur Gewährung von Zuschüssen.",
    "stand": "2025-09-18",
    "quelle": "https://www.foerderdatenbank.de/Land/Hamburg/hamburg-digital-check.xml",
    "lizenz": "CC BY 4.0 — Förderdatenbank des Bundes",
}


@pytest.fixture
def requests(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        return io.BytesIO(json.dumps([ITEM]).encode())

    monkeypatch.setenv("APIFY_TOKEN", "test-token")
    monkeypatch.setattr(foerderdatenbank.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_search_sends_filters_to_the_actor(requests):
    programmes = foerderdatenbank.search_programmes("digitalisierung handwerk", state="Hamburg")

    request = requests[0]
    assert request.full_url.endswith("/run-sync-get-dataset-items")
    assert request.get_header("Authorization") == "Bearer test-token"
    assert json.loads(request.data) == {
        "suche": "digitalisierung handwerk",
        "bundesland": "Hamburg",
        "ebene": "",
        "nurAktuelle": True,
        "maxResults": 20,
    }
    assert programmes[0].title == "Hamburg Digital Check"
    assert programmes[0].who_is_funded == "KMU mit Sitz in Hamburg."
    assert programmes[0].source_url == ITEM["quelle"]


def test_finished_run_is_read_without_starting_a_new_one(requests):
    programmes = foerderdatenbank.programmes_from_run("run123")

    assert requests[0].full_url == "https://api.apify.com/v2/actor-runs/run123/dataset/items"
    assert requests[0].data is None
    assert programmes[0].state == "Hamburg"


def test_missing_token_explains_the_fix(monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="APIFY_TOKEN"):
        foerderdatenbank.search_programmes("handwerk")
