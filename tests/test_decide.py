from datetime import date
from types import SimpleNamespace

import pytest

from pipeline import combine, decide
from pipeline.combine import Link, LinkCheck, LinkChecks
from pipeline.decide import Effort, worth
from pipeline.knockout import Finding, Result
from pipeline.models import Rule
from pipeline.research import Fact, Research


def rule(n: int) -> Rule:
    return Rule(
        id=f"kfw-{n}",
        programme_id="kfw",
        requirement=f"Requirement {n}",
        quote=f"Wortlaut der Regel {n}.",
        place="p. 1",
        question=6,
    )


def result(verdict: str, *findings: Finding, **extra) -> Result:
    return Result("kfw", verdict, list(findings), **extra)


EFFORT = Effort(hours=40, rate=50, chance_low=0.3, chance_high=0.6)


def test_worth_is_amount_times_chance_minus_time():
    w = worth(10_000, EFFORT)
    assert (w.cost, w.low, w.high, w.verdict) == (2000, 1000, 4000, "worth_it")


def test_worth_depends_when_the_range_crosses_zero():
    assert worth(5_000, EFFORT).verdict == "depends"  # -500 to 1000


def test_worth_not_when_even_the_high_chance_loses():
    assert worth(3_000, EFFORT).verdict == "not_worth_it"  # -1100 to -200


@pytest.mark.parametrize(
    "text, value",
    [
        ("bis zu 125.000 Euro", 125_000),
        ("Zuschuss bis 50 %, max. 50.000 €", 50_000),
        ("bis zu 1,5 Mio. EUR", 1_500_000),
        ("50 % der Kosten", None),
    ],
)
def test_euros_reads_the_largest_sum(text, value):
    assert decide.euros(text) == value


def test_skip_quotes_the_rule_that_rejects():
    outcome = decide.decide(result("skip", Finding(rule(1), "stops", "r", "")), None)
    assert outcome.outcome == "not_worth"
    assert outcome.rejected_by == [("Wortlaut der Regel 1.", "p. 1")]


def test_skip_for_a_closed_programme_quotes_the_deadline():
    closed = Fact(topic="deadline", fact="Ended", quote="Antragsschluss 30.06.2026", place="x")
    outcome = decide.decide(result("skip", closed=closed), None)
    assert outcome.rejected_by == [("Antragsschluss 30.06.2026", "x")]


def test_numbers_that_lose_money_mean_not_worth_it():
    outcome = decide.decide(result("apply"), worth(3_000, EFFORT))
    assert outcome.outcome == "not_worth" and not outcome.prepare_application


def test_fix_names_gap_fix_and_what_it_unlocks():
    gap = Finding(rule(2), "fixable", "Not applied yet.", "Apply at your bank first.")
    links = [Link("kfw", "grant", "opens", "pays the own share", [("q", "p")])]
    outcome = decide.decide(result("fix_first", gap), None, links)
    assert outcome.outcome == "fix"
    assert outcome.gaps[0].quote == "Wortlaut der Regel 2."
    assert outcome.gaps[0].fix == "Apply at your bank first."
    assert outcome.unlocks == ["grant"]


def test_fix_without_a_named_step_asks_instead_of_guessing():
    outcome = decide.decide(result("fix_first", Finding(rule(2), "fixable", "r", "")), None)
    assert outcome.outcome == "ask" and not outcome.gaps


def test_ask_first_passes_the_questions():
    outcome = decide.decide(result("ask_first", questions=["Has the project started?"]), None)
    assert outcome.outcome == "ask" and outcome.questions == ["Has the project started?"]


def test_apply_when_rules_are_met_and_worth_it():
    outcome = decide.decide(result("apply"), worth(10_000, EFFORT))
    assert outcome.outcome == "apply" and outcome.prepare_application


def research(programme_id: str, *facts: Fact) -> Research:
    return Research(
        programme_id=programme_id,
        source_url="",
        why_picked="",
        name=programme_id,
        kind="grant",
        amount="",
        open_until=date(2027, 1, 1),
        rules=[],
        facts=list(facts),
        not_stated=[],
        experiences=[],
        unverified=[],
        fetched=[],
    )


def combining(quote: str) -> Fact:
    return Fact(topic="combining", fact="f", quote=quote, place="p. 2")


class FakeClient:
    def __init__(self, links: list[LinkCheck]):
        self.calls = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))
        self.links = links

    def parse(self, **request):
        self.calls += 1
        self.request = request
        return SimpleNamespace(
            stop_reason="end_turn", stop_details=None, parsed_output=LinkChecks(links=self.links)
        )


def link(first, second, *fact_ids, relation="together") -> LinkCheck:
    return LinkCheck(
        first=first, second=second, relation=relation, fact_ids=list(fact_ids), reason="r"
    )


def test_combine_keeps_only_links_resting_on_their_own_quotes():
    programmes = [
        research("a", combining("Kumulierung zulässig.")),
        research("b"),
        research("c", combining("Nicht kombinierbar.")),
    ]
    client = FakeClient(
        [
            link("a", "b", "a#0"),
            link("a", "b", "c#0", relation="blocks"),  # c's fact doesn't speak to a and b
            link("b", "c", relation="blocks"),  # no quote at all
            link("a", "b", "a#0", "a#9"),  # an invented fact id
            link("a", "x", "a#0"),  # an unknown programme
        ]
    )
    links = combine.combine(client, programmes)
    assert [(lk.first, lk.second, lk.relation) for lk in links] == [("a", "b", "together")]
    assert links[0].quotes == [("Kumulierung zulässig.", "p. 2")]


def test_combine_asks_nothing_without_quoted_combining_rules():
    client = FakeClient([])
    assert combine.combine(client, [research("a"), research("b")]) == []
    assert client.calls == 0
