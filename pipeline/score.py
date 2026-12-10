"""Score our agent and the plain chatbot against the verdict answer key.

Every case runs through both. Our agent is the knockout check on each programme's researched
rules; the chatbot gets one prompt. The chatbot runs three times, since its answers vary; our
agent runs once, because the fixed rules decide. The raw run is saved for the demo to read.

    uv run python -m pipeline.score
"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

from pipeline import baseline, knockout
from pipeline.extract import MODEL, ROOT, ExtractionStopped
from pipeline.models import Answers

KEY_PATH = ROOT / "data" / "answer_keys" / "verdicts.json"
SCORECARD_PATH = ROOT / "results" / "scorecard.json"
BASELINE_RUNS = 3
# claude-opus-5-5, US dollars per million tokens.
PRICE_PER_MTOK = {"input_tokens": 4.0, "output_tokens": 20.0}


class Case(BaseModel):
    id: str
    description: str
    source: str
    changes: dict = {}
    done_fixes: list[str] = []
    notes: str = ""  # what the chatbot is told in place of done_fixes
    expected: dict[str, baseline.VerdictName]


class AnswerKey(BaseModel):
    today: date
    programmes: list[dict]
    base_answers: dict
    cases: list[Case]

    def answers(self, case: Case) -> Answers:
        return Answers.model_validate(self.base_answers | case.changes)


def load_key(path: Path = KEY_PATH) -> AnswerKey:
    return AnswerKey.model_validate_json(path.read_text())


def our_agent(
    client: anthropic.Anthropic, answers: Answers, programme_id: str, today: date
) -> tuple[str | None, str | None]:
    """The knockout verdict for one programme, or the reason it couldn't give one."""
    try:
        rules, research = knockout.load_programme(programme_id)
        result = knockout.check_programme(client, answers, rules, today, research)
    except (knockout.CheckStopped, FileNotFoundError) as error:
        # A programme it can't check scores as wrong, never as skipped.
        return None, str(error)
    return ("apply_reduced" if result.verdict == "apply_less" else result.verdict), None


def run_ours(client: anthropic.Anthropic, key: AnswerKey) -> dict:
    # Done fixes have no field in the answers, so knockout checks those cases as answered.
    jobs = [(c, p) for c in key.cases for p in c.expected]
    with ThreadPoolExecutor(max_workers=8) as pool:
        done = list(
            pool.map(lambda job: our_agent(client, key.answers(job[0]), job[1], key.today), jobs)
        )
    verdicts: dict[str, dict[str, str]] = {}
    errors: dict[str, str] = {}
    for (case, programme_id), (given, error) in zip(jobs, done, strict=True):
        if given:
            verdicts.setdefault(case.id, {})[programme_id] = given
        if error:
            errors[f"{case.id}/{programme_id}"] = error
    return {"verdicts": verdicts, "errors": errors}


def run_baseline(client: anthropic.Anthropic, key: AnswerKey) -> dict:
    def one(case: Case) -> tuple[str, dict, dict, str | None]:
        try:
            verdicts, usage = baseline.ask(
                client, key.answers(case), key.programmes, key.today.isoformat(), case.notes
            )
            return case.id, verdicts, usage, None
        except ExtractionStopped as error:
            # A refusal or cut-off scores as wrong on every verdict, never as skipped.
            return case.id, {}, {}, str(error)

    with ThreadPoolExecutor(max_workers=len(key.cases)) as pool:
        done = list(pool.map(one, key.cases))
    usage = {"input_tokens": 0, "output_tokens": 0}
    for _, _, used, _ in done:
        for name, count in used.items():
            usage[name] += count
    return {
        "verdicts": {case_id: verdicts for case_id, verdicts, _, _ in done},
        "errors": {case_id: error for case_id, _, _, error in done if error},
        "usage": usage,
    }


def score_run(key: AnswerKey, run: dict) -> dict:
    """Adds the right count overall and per programme to one run."""
    right = 0
    per_programme: dict[str, int] = {}
    for case in key.cases:
        given = run["verdicts"].get(case.id, {})
        for programme_id, expected in case.expected.items():
            hit = given.get(programme_id) == expected
            right += hit
            per_programme[programme_id] = per_programme.get(programme_id, 0) + hit
    return run | {"right": right, "per_programme": per_programme}


def summarise(key: AnswerKey, label: str, runs: list[dict]) -> dict:
    scored = [score_run(key, run) for run in runs]
    of_per_programme: dict[str, int] = {}
    for case in key.cases:
        for programme_id in case.expected:
            of_per_programme[programme_id] = of_per_programme.get(programme_id, 0) + 1
    rights = [run["right"] for run in scored]
    return {
        "label": label,
        "runs": scored,
        "right_min": min(rights),
        "right_max": max(rights),
        "per_programme": {
            programme_id: {
                "of": of,
                "min": min(run["per_programme"][programme_id] for run in scored),
                "max": max(run["per_programme"][programme_id] for run in scored),
            }
            for programme_id, of in of_per_programme.items()
        },
    }


def cost_usd(runs: list[dict]) -> float:
    return sum(
        run.get("usage", {}).get(name, 0) * price / 1_000_000
        for run in runs
        for name, price in PRICE_PER_MTOK.items()
    )


def scorecard(client: anthropic.Anthropic, key: AnswerKey) -> dict:
    baseline_runs = [run_baseline(client, key) for _ in range(BASELINE_RUNS)]
    chatbot = summarise(key, "Plain chatbot, one prompt", baseline_runs)
    chatbot["cost_usd"] = round(cost_usd(baseline_runs), 4)
    return {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": MODEL,
        "answer_key": str(KEY_PATH.relative_to(ROOT)),
        "total": sum(len(case.expected) for case in key.cases),
        "systems": {
            "ours": summarise(
                key, "Our agent: knockout on researched rules", [run_ours(client, key)]
            ),
            "baseline": chatbot,
        },
    }


def main() -> None:
    load_dotenv()
    key = load_key()
    card = scorecard(anthropic.Anthropic(), key)
    SCORECARD_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCORECARD_PATH.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n")
    total = card["total"]
    for system in card["systems"].values():
        low, high = system["right_min"], system["right_max"]
        span = f"{low}" if low == high else f"{low}–{high}"
        print(f"{system['label']}: {span} of {total} right")
        for programme_id, counts in system["per_programme"].items():
            low, high = counts["min"], counts["max"]
            span = f"{low}" if low == high else f"{low}–{high}"
            print(f"  {programme_id}: {span} of {counts['of']}")
    print(f"Chatbot cost: ${card['systems']['baseline']['cost_usd']}")
    print(f"Saved {SCORECARD_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
