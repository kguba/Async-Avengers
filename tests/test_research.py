from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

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


def test_quotes_not_in_the_sources_are_set_aside(monkeypatch, lena):
    cited = ["Antragsberechtigt sind kleine Unternehmen mit Sitz in Bayern."]
    findings = research.Findings(
        name="Digitalbonus Bayern",
        kind="grant",
        amount="50% of costs, up to €10,000",
        open_until=None,
        requirements=[
            research.Requirement(
                requirement="Small company based in Bavaria",
                quote="kleine Unternehmen mit Sitz in Bayern",
                place="Richtlinie, p. 2",
                question=1,
            ),
            research.Requirement(
                requirement="Invented",
                quote="Nur Unternehmen mit Gründerinnen",
                place="p. 9",
                question=3,
            ),
        ],
        facts=[],
        not_stated=["deadline"],
    )
    monkeypatch.setattr(research, "_read_rules", lambda a, p: ("report", cited, ["url"]))
    monkeypatch.setattr(research, "_client", lambda: FakeClient(findings))

    result = research.research_programme(lena, PROGRAMME)

    assert result.programme_id == "digitalbonus"
    assert [r.id for r in result.rules] == ["digitalbonus-1"]
    assert result.rules[0].quote == "kleine Unternehmen mit Sitz in Bayern"
    assert result.unverified == ["Nur Unternehmen mit Gründerinnen (p. 9)"]


def test_quote_matching_ignores_layout_and_allows_ellipses():
    cited = ["Antragsberechtigt  sind\nkleine Unternehmen, die ihren Sitz in Bayern haben."]

    assert research._is_quoted("„Antragsberechtigt sind kleine Unternehmen“", cited)
    assert research._is_quoted("Antragsberechtigt sind … Sitz in Bayern", cited)
    assert not research._is_quoted("Antragsberechtigt sind große Unternehmen", cited)
