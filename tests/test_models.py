import pytest
from pydantic import ValidationError

from pipeline.models import Answers, Founder, Rule


def test_lena_answers_validate(lena):
    assert Answers.model_validate(lena.model_dump()) == lena


def test_founder_share_above_100_is_rejected():
    with pytest.raises(ValidationError):
        Founder(share_percent=101, role="CEO", full_time=True)


@pytest.mark.parametrize("question", [0, 7])
def test_rule_question_outside_1_to_6_is_rejected(question):
    with pytest.raises(ValidationError):
        Rule(
            id="r1",
            programme_id="kfw-startgeld",
            requirement="Apply before the project starts.",
            quote="…",
            place="p. 1",
            question=question,
        )
