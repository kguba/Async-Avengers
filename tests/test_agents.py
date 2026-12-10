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
    agents.DECIDED.clear()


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
    assert 'href="https://x/start.xml"' in page and "To the programme" in page


def test_find_ranks_the_programmes_best_first(monkeypatch):
    other = Programme("Other", "Bund", "", "", "", "", "", "", "", "", "https://x/other.xml")
    monkeypatch.setattr(
        agents.foerderdatenbank, "search_programmes", lambda *a, **k: [other, PROGRAMME]
    )
    monkeypatch.setattr(
        agents.research, "rank_programmes", lambda a, p, top: [(PROGRAMME, "Fits.")]
    )
    page = run("find", words="Gründung")
    assert page.index("Start?Zuschuss!") < page.index("Fits.") < page.index("Other matches (1)")
    assert page.index("Other matches (1)") < page.index(">Other<")


def test_research_lists_results_in_the_ranked_order(monkeypatch, tmp_path):
    second = Programme("Second", "Bund", "", "", "", "", "", "", "", "", "https://x/b.xml")
    monkeypatch.setattr(
        agents.foerderdatenbank, "search_programmes", lambda *a, **k: [PROGRAMME, second]
    )
    monkeypatch.setattr(
        agents.research, "rank_programmes", lambda *a: [(PROGRAMME, "1st"), (second, "2nd")]
    )

    def slow_first(answers, p, why):
        if p is PROGRAMME:
            time.sleep(0.2)  # finishes last, still listed first
        found = research(p.title.lower()[:5])
        return found.model_copy(update={"name": p.title})

    monkeypatch.setattr(agents.research, "research_programme", slow_first)
    page = run("research", words="Gründung", top="1")
    assert page.index(">Start?Zuschuss!<") < page.index(">Second<")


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
    assert "13.000 € to 28.000 €" in page
    assert 'hx-post="/agents/draft"' in page and 'id="draft-decide-start"' in page
    assert 'href="https://x/start.xml"' in page


def test_missing_key_is_named_before_anything_runs(monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN")
    page = client.post("/agents/find", data=FORM).text
    assert "Set APIFY_TOKEN in .env" in page


def test_results_page_has_the_agent_buttons():
    page = client.get("/check?example=lena").text
    for step in ("find", "research", "knockout", "decide"):
        assert f'hx-post="/agents/{step}"' in page


def finding(n: int, status: str, action: str = "") -> Finding:
    rule = Rule(
        id=f"start-{n}",
        programme_id="start",
        requirement=f"R{n}",
        quote=f"Regel {n}.",
        place=f"p. {n}",
        question=6,
    )
    return Finding(rule, status, f"reason {n}", action)


def test_card_shows_the_deciding_quote_and_the_grant_amount():
    result = knockout.verdict("start", [finding(1, "ok"), finding(2, "unclear", "Ask: tech?")])
    result.amount = "bis zu 50.000 Euro"
    card = agents.card(result, research())
    assert (card.verdict, card.reason, card.question) == ("ask_first", "reason 2", "Ask: tech?")
    assert card.quotes == [("Regel 2.", "p. 2")]
    assert card.amount_eur == 50_000 and card.deadline == "1 Jan 2027"


def test_ticking_every_fix_turns_the_card_to_apply_without_claude():
    result = knockout.verdict("start", [finding(1, "fixable", "Ask the bank."), finding(2, "ok")])
    assert agents.card(result, research()).verdict == "fix_first"
    card = agents.card(result, research(), frozenset({"start-1"}))
    assert card.verdict == "apply" and card.quotes == [] and card.fixes[0].done


def test_a_closed_programme_quotes_its_deadline():
    closed = knockout.Fact(
        topic="deadline", fact="The round ended.", quote="Frist vorbei.", place="x"
    )
    card = agents.card(Result("start", "skip", [], closed=closed), research())
    assert (card.verdict, card.reason, card.quotes) == (
        "skip",
        "The round ended.",
        [("Frist vorbei.", "x")],
    )


def test_own_company_cards_come_from_the_real_check(monkeypatch):
    real = {**FORM, "real": "1"}
    page = client.post("/check", data=real).text
    assert "Check with the real engine" in page and 'hx-trigger="load, click"' not in page

    result = knockout.verdict("start", [finding(1, "stops")])
    monkeypatch.setattr(decide, "check_all", lambda *a: [("start", (result, research()))])
    assert 'hx-post="/check"' in run("knockout")  # the finished check reloads the cards
    page = client.post("/check", data=real).text
    assert 'data-verdict="skip"' in page and "“Regel 1.” (p. 1)" in page


def test_decide_puts_the_worth_range_on_the_card(monkeypatch):
    result = Result("start", "apply", [], amount="bis zu 50.000 Euro")
    monkeypatch.setattr(decide, "check_all", lambda *a: [("start", (result, research()))])
    monkeypatch.setattr(decide.combine, "combine", lambda client, programmes: [])
    run("decide", hours="40", rate="50", chance_low="30", chance_high="60")
    page = client.post("/check", data={**FORM, "real": "1"}).text
    assert "Worth €13,000 to €28,000" in page and "Prepare application" in page


def test_save_and_run_starts_the_check_for_new_answers():
    page = client.post("/check", data={**FORM, "real": "1", "run": "1", "context": "New."}).text
    assert 'hx-trigger="load, click"' in page
