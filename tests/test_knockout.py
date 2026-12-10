from datetime import date
from types import SimpleNamespace

import pytest

from pipeline import knockout
from pipeline.knockout import Finding, RuleCheck, RuleChecks
from pipeline.models import Rule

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
