from datetime import date
from types import SimpleNamespace

import pytest

from pipeline import knockout
from pipeline.knockout import Finding, RuleCheck, RuleChecks
from pipeline.models import Rule
from pipeline.research import Experience, Fact, Research

TODAY = date(2026, 12, 10)


def rule(n: int, question: int = 6) -> Rule:
    return Rule(
        id=f"kfw-{n}",
        programme_id="kfw",
        requirement=f"Requirement {n}",
        quote=f"Wortlaut der Regel {n}.",
        place="p. 1",
        question=question,
    )


def finding(n: int, status: str, action: str = "") -> Finding:
    return Finding(rule(n), status, f"reason {n}", action)


class FakeClient:
    def __init__(self, checks: list[RuleCheck]):
        self.request = None
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))
        self.checks = checks

    def parse(self, **request):
        self.request = request
        return SimpleNamespace(
            stop_reason="end_turn",
            stop_details=None,
            parsed_output=RuleChecks(checks=self.checks),
        )


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (["ok", "check_yourself"], "apply"),
        (["ok", "partly"], "apply_less"),
        (["partly", "fixable"], "fix_first"),
        (["fixable", "missing"], "ask_first"),
        (["fixable", "unclear"], "ask_first"),
        (["unclear", "stops", "missing"], "skip"),
    ],
)
def test_the_worst_status_decides_in_the_agreed_order(statuses, expected):
    findings = [finding(n, s) for n, s in enumerate(statuses, 1)]

    assert knockout.verdict("kfw", findings).verdict == expected


def test_verdict_names_its_deciding_rules_and_collects_actions():
    findings = [
        finding(1, "fixable", "Apply at your bank before you sign."),
        finding(2, "fixable", "All three owners agree to be liable."),
        finding(3, "check_yourself", "Ask your bank which collateral it needs."),
        finding(4, "ok"),
    ]

    result = knockout.verdict("kfw", findings)

    assert result.verdict == "fix_first"
    assert [f.rule.id for f in result.deciding] == ["kfw-1", "kfw-2"]
    assert result.fixes == [
        "Apply at your bank before you sign.",
        "All three owners agree to be liable.",
    ]
    assert result.to_check == ["Ask your bank which collateral it needs."]


def test_quotes_come_from_the_saved_rules_and_skipped_rules_are_not_passes(lena):
    rules = [rule(1), rule(2)]
    client = FakeClient(
        [
            RuleCheck(rule_id="kfw-1", status="ok", reason="Fine", action=""),
            RuleCheck(rule_id="made-up", status="stops", reason="Invented", action=""),
        ]
    )

    result = knockout.check_programme(client, lena, rules, TODAY)

    # The invented id is ignored; the rule Claude left out becomes a question, never Apply.
    assert result.verdict == "ask_first"
    assert result.deciding[0].rule.quote == "Wortlaut der Regel 2."
    assert result.questions == ["Check this rule yourself: Requirement 2"]


def test_request_caches_the_rules_and_sends_the_answers_after_them(lena):
    client = FakeClient([])

    knockout.judge_rules(client, lena, [rule(1)], TODAY)

    rules_block, answers_block = client.request["messages"][0]["content"]
    assert "Wortlaut der Regel 1." in rules_block["text"]
    assert rules_block["cache_control"] == {"type": "ephemeral"}
    assert "2026-12-10" in answers_block["text"]
    assert "Munich" in answers_block["text"]


def test_refusal_gives_no_verdict(lena):
    client = FakeClient([])
    client.parse = lambda **request: SimpleNamespace(
        stop_reason="refusal", stop_details="policy", parsed_output=None
    )
    client.beta = SimpleNamespace(messages=SimpleNamespace(parse=client.parse))

    with pytest.raises(knockout.CheckStopped):
        knockout.check_programme(client, lena, [rule(1)], TODAY)


def test_saved_kfw_rules_load():
    rules = knockout.load_rules("kfw-startgeld")

    assert len(rules) > 10
    assert all(r.programme_id == "kfw-startgeld" for r in rules)


def research_result(open_until=None, deadline_fact=True) -> Research:
    facts = [Fact(topic="amount", fact="Pays 50%", quote="Zuschuss von 50 %", place="p. 2")]
    if deadline_fact:
        facts.append(
            Fact(topic="deadline", fact="Apply by 1 Dec", quote="bis 1.12.2026", place="p. 3")
        )
    return Research(
        programme_id="kfw",
        source_url="https://example.org",
        why_picked="",
        name="KfW",
        kind="loan",
        amount="up to €200,000",
        open_until=open_until,
        rules=[rule(1)],
        facts=facts,
        not_stated=[],
        experiences=[
            Experience(
                topic="effort",
                summary="Bank was slow",
                quote="Die Bank hat ewig gebraucht",
                source="https://example.org/forum",
            )
        ],
        unverified=[],
        fetched=[],
    )


def test_research_facts_reach_claude_but_experiences_only_reach_the_screen(lena):
    client = FakeClient([RuleCheck(rule_id="kfw-1", status="ok", reason="Fine", action="")])
    research = research_result()

    result = knockout.check_programme(client, lena, research.rules, TODAY, research)

    sent = str(client.request["messages"])
    assert "Zuschuss von 50 %" in sent
    assert "ewig gebraucht" not in sent
    assert result.verdict == "apply"
    assert result.amount == "up to €200,000"
    assert [e.summary for e in result.experiences] == ["Bank was slow"]


def test_a_quoted_deadline_that_has_passed_skips_without_asking_claude(lena):
    client = FakeClient([])
    research = research_result(open_until=date(2026, 12, 1))

    result = knockout.check_programme(client, lena, research.rules, TODAY, research)

    assert result.verdict == "skip"
    assert result.closed.quote == "bis 1.12.2026"
    assert client.request is None


def test_a_passed_date_without_a_quote_does_not_decide(lena):
    client = FakeClient([RuleCheck(rule_id="kfw-1", status="ok", reason="Fine", action="")])
    research = research_result(open_until=date(2026, 12, 1), deadline_fact=False)

    result = knockout.check_programme(client, lena, research.rules, TODAY, research)

    assert result.verdict == "apply"


def test_research_result_is_preferred_over_hand_extracted_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(knockout, "RESEARCH_DIR", tmp_path)
    (tmp_path / "kfw-startgeld.json").write_text(research_result().model_dump_json())

    rules, research = knockout.load_programme("kfw-startgeld")

    assert research is not None
    assert [r.id for r in rules] == ["kfw-1"]


def test_no_rules_means_no_verdict(lena):
    research = research_result()
    research.rules = []

    with pytest.raises(knockout.CheckStopped, match="No verified rules"):
        knockout.check_programme(FakeClient([]), lena, [], TODAY, research)


def test_request_stays_under_the_sdk_limit_for_unstreamed_calls(lena):
    client = FakeClient([])

    knockout.judge_rules(client, lena, [rule(1)], TODAY)

    assert client.request["max_tokens"] <= 16000
