from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from pipeline.models import Answers, Check, Founder, Rule, Verdict

RULES_DIR = Path(__file__).resolve().parent.parent / "data" / "rules"


def make_rule(**fields) -> Rule:
    return Rule(
        **{
            "id": "r1",
            "programme_id": "kfw-startgeld",
            "requirement": "Apply before the project starts.",
            "quote": "…",
            "place": "p. 1",
            "question": 6,
            **fields,
        }
    )


def test_lena_answers_validate(lena):
    assert Answers.model_validate(lena.model_dump()) == lena


def test_context_is_optional_and_kept(lena):
    assert lena.context == ""
    answers = Answers.model_validate(
        {**lena.model_dump(), "context": "We plan to hire two developers."}
    )
    assert answers.context == "We plan to hire two developers."


def test_founder_share_above_100_is_rejected():
    with pytest.raises(ValidationError):
        Founder(share_percent=101, role="CEO", full_time=True)


@pytest.mark.parametrize("question", [0, 7])
def test_rule_question_outside_1_to_6_is_rejected(question):
    with pytest.raises(ValidationError):
        make_rule(question=question)


@pytest.mark.parametrize("path", sorted(RULES_DIR.glob("*.json")), ids=lambda p: p.stem)
def test_saved_rules_still_validate(path):
    assert TypeAdapter(list[Rule]).validate_json(path.read_bytes())


def test_extracted_rule_has_no_level_yet():
    assert make_rule().level is None


def test_rule_from_the_table_carries_level_reach_action_and_source():
    rule = make_rule(
        fails_if="An order for the project is already signed.",
        level="hard_stop",
        reach="project",
        action="Apply before you sign the order.",
        source="KfW leaflet",
    )
    assert (rule.level, rule.reach) == ("hard_stop", "project")


@pytest.mark.parametrize("field, value", [("level", "fatal"), ("reach", "company")])
def test_rule_level_and_reach_outside_the_table_are_rejected(field, value):
    with pytest.raises(ValidationError):
        make_rule(**{field: value})


def test_apply_needs_no_deciding_rule():
    rule = make_rule(level="hard_stop")
    verdict = Verdict(
        programme_id="kfw-startgeld",
        verdict="apply",
        checks=[Check(rule=rule, outcome="passes", reason="Nothing is signed yet.")],
    )
    assert verdict.deciding_rules == []


@pytest.mark.parametrize("value", ["skip", "ask_first", "fix_first", "apply_reduced"])
def test_any_verdict_but_apply_must_name_a_rule(value):
    with pytest.raises(ValidationError, match="deciding rule"):
        Verdict(programme_id="kfw-startgeld", verdict=value)


def test_unclear_rule_gives_ask_first_with_the_rule():
    rule = make_rule(level="unclear")
    check = Check(rule=rule, outcome="unknown", reason="No answer about signed orders yet.")
    verdict = Verdict(
        programme_id="kfw-startgeld", verdict="ask_first", deciding_rules=[rule], checks=[check]
    )
    assert verdict.checks[0].outcome == "unknown"


def test_old_three_level_verdict_names_are_gone():
    with pytest.raises(ValidationError):
        Verdict(programme_id="kfw-startgeld", verdict="fix", deciding_rules=[make_rule()])
