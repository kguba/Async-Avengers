from datetime import date
from types import SimpleNamespace

from pipeline import knockout, score
from pipeline.baseline import BaselineAnswer, ProgrammeVerdict


class FakeClient:
    """Stands in for anthropic.Anthropic: answers every call with the next canned verdicts."""

    def __init__(self, replies):
        self.replies = iter(replies)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **kwargs):
        stop_reason, verdicts = next(self.replies)
        parsed = BaselineAnswer(
            verdicts=[
                ProgrammeVerdict(programme_id=p, verdict=v, why="") for p, v in verdicts.items()
            ]
        )
        return SimpleNamespace(
            stop_reason=stop_reason,
            stop_details=None,
            parsed_output=parsed,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )


def all_right(key):
    return [("end_turn", case.expected) for case in key.cases]


def test_key_loads_with_valid_answers_for_every_case():
    key = score.load_key()
    assert [case.id for case in key.cases][:2] == ["lena", "lena-gbr-2024"]
    assert sum(len(case.expected) for case in key.cases) == 16
    programme_ids = {p["id"] for p in key.programmes}
    for case in key.cases:
        assert key.answers(case).product
        assert set(case.expected) <= programme_ids
    berlin = next(case for case in key.cases if case.id == "berlin")
    assert key.answers(berlin).city == "Berlin"


def test_score_counts_right_and_wrong():
    key = score.load_key()
    run = {"verdicts": {case.id: dict(case.expected) for case in key.cases}}
    run["verdicts"]["lena"]["sage-impact"] = "skip"
    del run["verdicts"]["berlin"]  # a missing answer is wrong, not skipped

    scored = score.score_run(key, run)

    assert scored["right"] == 14
    assert scored["per_programme"]["sage-impact"] == 3
    assert scored["per_programme"]["start-zuschuss"] == 2


def test_ranges_over_three_baseline_runs():
    key = score.load_key()
    replies = all_right(key)
    wrong_once = [(stop, dict(expected)) for stop, expected in all_right(key)]
    wrong_once[0][1]["kfw-startgeld"] = "apply"
    refused = [("refusal", {})] + all_right(key)[1:]
    client = FakeClient(replies + wrong_once + refused)

    # Cases run in parallel, so replies must not depend on order: run one at a time here.
    runs = []
    for _ in range(3):
        verdicts = {}
        for case in key.cases:
            try:
                verdicts[case.id], _ = score.baseline.ask(
                    client, key.answers(case), key.programmes, "2026-12-10"
                )
            except score.ExtractionStopped:
                verdicts[case.id] = {}
        runs.append({"verdicts": verdicts})
    summary = score.summarise(key, "chatbot", runs)

    assert [run["right"] for run in summary["runs"]] == [16, 15, 10]
    assert (summary["right_min"], summary["right_max"]) == (10, 16)
    assert summary["per_programme"]["kfw-startgeld"] == {"of": 3, "min": 2, "max": 3}


def test_run_baseline_records_refusal_and_usage():
    key = score.load_key()
    client = FakeClient([("refusal", {})] * len(key.cases))

    run = score.run_baseline(client, key)

    assert set(run["errors"]) == {case.id for case in key.cases}
    assert score.score_run(key, run)["right"] == 0
    assert run["usage"] == {"input_tokens": 0, "output_tokens": 0}


def test_our_agent_uses_the_five_verdict_names(lena, monkeypatch):
    monkeypatch.setattr(knockout, "load_programme", lambda programme_id: ([], None))
    result = knockout.Result(programme_id="start-zuschuss", verdict="apply_less", deciding=[])
    monkeypatch.setattr(knockout, "check_programme", lambda *args: result)

    assert score.our_agent(None, lena, "start-zuschuss", date(2026, 12, 10)) == (
        "apply_reduced",
        None,
    )


def test_our_agent_scores_a_programme_it_cannot_check_as_wrong(lena, monkeypatch):
    def no_rules(*args):
        raise knockout.CheckStopped("No verified rules saved for this programme.")

    monkeypatch.setattr(knockout, "load_programme", lambda programme_id: ([], None))
    monkeypatch.setattr(knockout, "check_programme", no_rules)

    given, error = score.our_agent(None, lena, "sage-impact", date(2026, 12, 10))
    assert given is None and "No verified rules" in error
