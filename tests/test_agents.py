import re
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

import agents
from app import app
from pipeline import decide, knockout
from pipeline.foerderdatenbank import Programme
from pipeline.knockout import Finding, Result
from pipeline.models import Rule
from pipeline.research import Research

client = TestClient(app)

# Lena's answers as the form posts them.
FORM = {
    "in_munich": "on",
    "legal_form": "GmbH",
    "first_registered": "2025-03-01",
    "founders-0-share": "100",
    "founders-0-role": "CEO",
    "founders-0-full_time": "on",
    "product": "Software for carers",
    "customers": "Small companies",
    "in_use": "Sold",
    "own_technology": "Existing AI",
    "benefit": "Carers keep their jobs",
    "costs_12_months_eur": "20000",
    "salaries_eur": "0",
}

PROGRAMME = Programme(
    "Start?Zuschuss!", "Land", "Bayern", "", "", "", "", "", "", "", "https://x/start.xml"
)


def research(programme_id: str = "start") -> Research:
    return Research(
        programme_id=programme_id,
        source_url="https://x/start.xml",
        why_picked="fits",
        name="Start?Zuschuss!",
        kind="grant",
        amount="bis zu 50.000 Euro",
        open_until=date(2027, 1, 1),
        rules=[],
        facts=[],
        not_stated=[],
        experiences=[],
        unverified=[],
        fetched=[],
    )


@pytest.fixture(autouse=True)
def keys(monkeypatch, tmp_path):
    monkeypatch.setenv("APIFY_TOKEN", "test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(knockout, "RESEARCH_DIR", tmp_path)
    monkeypatch.setattr(agents, "_client", lambda: None)
    agents.CHECKED.clear()


def run(step: str, **extra) -> str:
    page = client.post(f"/agents/{step}", data={**FORM, **extra}).text
    for _ in range(100):
        match = re.search(r'hx-get="/agents/jobs/(\w+)"', page)
        if not match:
            return page
        time.sleep(0.02)
        page = client.get(f"/agents/jobs/{match.group(1)}").text
    raise AssertionError("the job never finished")


def test_find_searches_the_state_from_the_answers(monkeypatch):
    calls = []
    monkeypatch.setattr(
        agents.foerderdatenbank,
        "search_programmes",
        lambda words, state, max_results: calls.append((words, state)) or [PROGRAMME],
    )
    page = run("find", words="Gründung")
    assert calls == [("Gründung", "Bayern")]
    assert "1 programmes found" in page and "Start?Zuschuss!" in page


def test_research_saves_each_programme(monkeypatch, tmp_path):
    monkeypatch.setattr(agents.foerderdatenbank, "search_programmes", lambda *a, **k: [PROGRAMME])
    monkeypatch.setattr(agents.research, "research_programme", lambda *a: research())
    page = run("research", words="Gründung", top="3")
    assert (tmp_path / "start.json").exists()
    assert "Saved Start?Zuschuss!" in page


def test_knockout_shows_verdict_and_quote(monkeypatch):
    rule = Rule(
        id="r1", programme_id="start", requirement="R", quote="Wortlaut.", place="p. 1", question=6
    )
    result = Result("start", "skip", [Finding(rule, "stops", "Too old.", "")])
    monkeypatch.setattr(decide, "check_all", lambda *a: [("start", (result, research()))])
    page = run("knockout")
    assert "Skip" in page and "Too old." in page and "Wortlaut." in page


def test_decide_reuses_the_knockout_and_shows_the_range(monkeypatch):
    checks = []
    result = Result("start", "apply", [], amount="bis zu 50.000 Euro")
    monkeypatch.setattr(
        decide, "check_all", lambda *a: checks.append(1) or [("start", (result, research()))]
    )
    monkeypatch.setattr(decide.combine, "combine", lambda client, programmes: [])
    run("knockout")
    page = run("decide", hours="40", rate="50", chance_low="30", chance_high="60")
    assert len(checks) == 1  # the knockout result was reused
    assert "13.000 € to 28.000 €" in page and "Prepare application" in page


def test_missing_key_is_named_before_anything_runs(monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN")
    page = client.post("/agents/find", data=FORM).text
    assert "Set APIFY_TOKEN in .env" in page


def test_results_page_has_the_agent_buttons():
    page = client.get("/check?example=lena").text
    for step in ("find", "research", "knockout", "decide"):
        assert f'hx-post="/agents/{step}"' in page
