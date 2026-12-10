from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import research
from pipeline.foerderdatenbank import Programme
from pipeline.models import Answers

PROGRAMME = Programme(
    title="Digitalbonus Bayern",
    level="Land",
    state="Bayern",
    summary="Zuschuss für Digitalisierung",
    who_is_funded="Kleine Unternehmen",
    target_group="",
    funding_rate="",
    keywords="",
    explanation="",
    updated="2024-01-01",
    source_url="https://www.foerderdatenbank.de/Land/Bayern/digitalbonus.xml",
)


class FakeClient:
    """Returns the queued parsed outputs in order, as the Claude API would."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **request):
        return SimpleNamespace(stop_reason="end_turn", parsed_output=self.outputs.pop(0))


def test_lena_file_matches_the_test_fixture(lena):
    path = Path(__file__).parent.parent / "data/companies/lena.json"

    assert Answers.model_validate_json(path.read_text()) == lena


def test_ranking_keeps_valid_picks_in_order(monkeypatch, lena):
    picks = [research.Pick(number=2, why="b"), research.Pick(number=9, why="x")]
    picks.append(research.Pick(number=1, why="a"))
    monkeypatch.setattr(research, "_client", lambda: FakeClient(research.Ranking(picks=picks)))

    ranked = research.rank_programmes(lena, [PROGRAMME, replace(PROGRAMME, title="Other")], top=10)

    assert [(p.title, why) for p, why in ranked] == [("Other", "b"), ("Digitalbonus Bayern", "a")]


RULE_QUOTE = "Antragsberechtigt sind kleine Unternehmen mit Sitz in Bayern."
FORUM_QUOTE = "Die Auszahlung hat bei uns fünf Monate gedauert."


def fake_searches(prompt, content):
    """The rules search cites the guideline; the experiences search cites a forum post."""
    if prompt == "research":
        return "rules report", [RULE_QUOTE], ["https://example.org/richtlinie.pdf"]
    return "experiences report", [FORUM_QUOTE], []


def requirement(quote, place="Richtlinie, p. 2"):
    return research.Requirement(requirement="r", quote=quote, place=place, question=1)


def test_each_quote_must_come_from_its_own_search(monkeypatch, lena):
    findings = research.Findings(
        name="Digitalbonus Bayern",
        kind="grant",
        amount="50% of costs, up to €10,000",
        open_until=None,
        requirements=[
            requirement("kleine Unternehmen mit Sitz in Bayern"),
            requirement("Nur Unternehmen mit Gründerinnen", "p. 9"),
            # A forum post is not a rule, even when its words are real.
            requirement(FORUM_QUOTE, "forum"),
        ],
        facts=[],
        not_stated=["deadline"],
        experiences=[
            research.Experience(
                topic="payout",
                summary="Payout took five months",
                quote="Auszahlung hat bei uns fünf Monate gedauert",
                source="https://example.org/forum",
            ),
            research.Experience(
                topic="approval",
                summary="Invented",
                quote="Alle wurden abgelehnt",
                source="https://example.org/other",
            ),
        ],
    )
    monkeypatch.setattr(research, "_cited_report", fake_searches)
    monkeypatch.setattr(research, "_client", lambda: FakeClient(findings))

    result = research.research_programme(lena, PROGRAMME)

    assert result.programme_id == "digitalbonus"
    assert [(r.id, r.quote) for r in result.rules] == [
        ("digitalbonus-1", "kleine Unternehmen mit Sitz in Bayern")
    ]
    assert [e.summary for e in result.experiences] == ["Payout took five months"]
    assert result.unverified == [
        "Nur Unternehmen mit Gründerinnen (p. 9)",
        f"{FORUM_QUOTE} (forum)",
        "Alle wurden abgelehnt (https://example.org/other)",
    ]


def test_quote_matching_ignores_layout_and_allows_ellipses():
    cited = ["Antragsberechtigt  sind\nkleine Unternehmen, die ihren Sitz in Bayern haben."]

    assert research._is_quoted("„Antragsberechtigt sind kleine Unternehmen“", cited)
    assert research._is_quoted("Antragsberechtigt sind … Sitz in Bayern", cited)
    assert not research._is_quoted("Antragsberechtigt sind große Unternehmen", cited)


def test_cited_report_writes_each_quote_and_its_place(monkeypatch):
    blocks = [
        SimpleNamespace(
            type="web_fetch_tool_result",
            content=SimpleNamespace(type="web_fetch_result", url="https://example.org/r.pdf"),
        ),
        SimpleNamespace(
            type="text",
            text="Only small companies may apply.",
            citations=[
                SimpleNamespace(
                    cited_text=RULE_QUOTE, document_title="Richtlinie", start_page_number=2
                )
            ],
        ),
        SimpleNamespace(
            type="text",
            text=" Payout was slow.",
            citations=[SimpleNamespace(cited_text=FORUM_QUOTE, url="https://example.org/forum")],
        ),
    ]
    final = SimpleNamespace(stop_reason="end_turn", container=None, content=blocks)
    stream = SimpleNamespace(get_final_message=lambda: final)

    class Stream:
        def __enter__(self):
            return stream

        def __exit__(self, *args):
            return False

    client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(stream=lambda **request: Stream()))
    )
    monkeypatch.setattr(research, "_client", lambda: client)

    report, quotes, fetched = research._cited_report("research", "programme")

    assert report == (
        f'Only small companies may apply. [quote: "{RULE_QUOTE}" (Richtlinie, p. 2)]'
        f' Payout was slow. [quote: "{FORUM_QUOTE}" (https://example.org/forum)]'
    )
    assert quotes == [RULE_QUOTE, FORUM_QUOTE]
    assert fetched == ["https://example.org/r.pdf"]


def test_rules_search_without_citations_saves_nothing(monkeypatch, lena):
    monkeypatch.setattr(
        research, "_cited_report", lambda prompt, content: ("report", [], ["https://x.org"])
    )

    with pytest.raises(RuntimeError, match="no citations"):
        research.research_programme(lena, PROGRAMME)


def test_web_tools_are_called_directly_so_results_can_be_cited():
    assert all(tool["allowed_callers"] == ["direct"] for tool in research._web_tools(3, 4))


def test_searches_are_capped_to_keep_research_short():
    for settings in research.SEARCHES.values():
        assert settings["searches"] <= 3 and settings["fetches"] <= 4
        assert settings["effort"] in ("low", "medium")
