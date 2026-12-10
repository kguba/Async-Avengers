"""Turn knockout verdicts into what the person sees: Apply, Fix this to get this, Not worth it, or
Ask first, with the money worked out.

Worth applying is plain arithmetic: amount × chance of approval − hours × hourly rate. The person
enters the hours, the rate and the chance as a range; the AI never estimates the chance, because
nobody has the data. The outcome comes from fixed code; every reason shown is a saved quote or
the person's own numbers.

    uv run python -m pipeline.decide data/companies/lena.json [programme-id ...] \\
        --hours 40 --rate 60 --chance 0.3-0.6 --amount kfw-startgeld=125000
"""

import argparse
import os
import re
import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import MappingProxyType

from pipeline import combine, knockout
from pipeline.knockout import CheckStopped, Result
from pipeline.models import Answers
from pipeline.research import Research


@dataclass
class Effort:
    hours: float
    rate: float  # euros per hour
    chance_low: float  # 0 to 1, entered by the person
    chance_high: float


@dataclass
class Worth:
    amount: float
    cost: float
    low: float
    high: float
    verdict: str  # worth_it, not_worth_it or depends


@dataclass
class Gap:
    requirement: str
    quote: str
    place: str
    fix: str


@dataclass
class Outcome:
    programme_id: str
    outcome: str  # apply, fix, not_worth, ask
    verdict: str  # the knockout verdict it comes from
    worth: Worth | None = None
    rejected_by: list[tuple[str, str]] = field(default_factory=list)  # (quote, place)
    gaps: list[Gap] = field(default_factory=list)
    unlocks: list[str] = field(default_factory=list)  # programmes this one opens, by id
    questions: list[str] = field(default_factory=list)
    prepare_application: bool = False


def worth(amount: float, effort: Effort) -> Worth:
    cost = effort.hours * effort.rate
    low = amount * effort.chance_low - cost
    high = amount * effort.chance_high - cost
    verdict = "not_worth_it" if high < 0 else "worth_it" if low > 0 else "depends"
    return Worth(amount, cost, low, high, verdict)


# "125.000 Euro", "1,5 Mio. EUR", "50.000 €"
EUROS = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*(Mio\.?|Millionen)?\s*(?:€|EUR|Euro)")


def euros(text: str) -> float | None:
    """The largest euro sum in the programme's amount text, or None if it names none."""
    sums = []
    for whole, decimals, million in EUROS.findall(text):
        value = float(whole.replace(".", "") + (f".{decimals}" if decimals else ""))
        sums.append(value * 1_000_000 if million else value)
    return max(sums, default=None)


def decide(result: Result, worth_: Worth | None, links: list[combine.Link] = ()) -> Outcome:
    outcome = Outcome(result.programme_id, "apply", result.verdict, worth=worth_)
    if result.verdict == "skip":
        outcome.outcome = "not_worth"
        if result.closed:
            outcome.rejected_by = [(result.closed.quote, result.closed.place)]
        outcome.rejected_by += [(f.rule.quote, f.rule.place) for f in result.deciding]
        return outcome
    if worth_ and worth_.verdict == "not_worth_it":
        outcome.outcome = "not_worth"  # the numbers say why: it costs more than it brings
        return outcome
    if result.verdict == "ask_first":
        outcome.outcome = "ask"
        outcome.questions = result.questions
        return outcome
    if result.verdict == "fix_first":
        outcome.outcome = "fix"
        # Only gaps with a step the knockout check named; the agent never fills one in.
        outcome.gaps = [
            Gap(f.rule.requirement, f.rule.quote, f.rule.place, f.action)
            for f in result.deciding
            if f.action
        ]
        if not outcome.gaps:
            outcome.outcome = "ask"
            outcome.questions = [f"How can you meet: {f.rule.requirement}" for f in result.deciding]
        outcome.unlocks = [
            link.second
            for link in links
            if link.first == result.programme_id and link.relation == "opens"
        ]
        return outcome
    outcome.prepare_application = True
    return outcome


Checked = tuple[Result, Research | None]


def check_all(client, answers: Answers, ids: list[str]) -> list[tuple[str, Checked | CheckStopped]]:
    """The knockout check for each programme, side by side; a stopped one keeps its reason."""

    def run(programme_id: str) -> Checked:
        rules, research = knockout.load_programme(programme_id)
        return knockout.check_programme(client, answers, rules, date.today(), research), research

    with ThreadPoolExecutor(max_workers=10) as pool:
        jobs = [(p, pool.submit(run, p)) for p in ids]
        done = []
        for programme_id, job in jobs:
            try:
                done.append((programme_id, job.result()))
            except CheckStopped as error:
                done.append((programme_id, error))
        return done


def decide_all(
    client,
    checked: list[Checked],
    effort: Effort | None,
    amounts: Mapping[str, float] = MappingProxyType({}),
) -> tuple[list[tuple[Outcome, Result]], list[combine.Link]]:
    links = combine.combine(
        client, [research for result, research in checked if research and result.verdict != "skip"]
    )
    decided = []
    for result, research in checked:
        # A loan's amount is borrowed, not given, so only a grant's amount is read from its text.
        amount = amounts.get(result.programme_id) or (
            euros(result.amount) if research and research.kind == "grant" else None
        )
        worth_ = worth(amount, effort) if effort and amount else None
        decided.append((decide(result, worth_, links), result))
    return decided, links


def _chance(text: str) -> tuple[float, float]:
    low, _, high = text.partition("-")
    low, high = float(low), float(high or low)
    if not 0 <= low <= high <= 1:
        raise argparse.ArgumentTypeError(
            "give the chance as LOW-HIGH between 0 and 1, e.g. 0.3-0.6"
        )
    return low, high


def _amount(text: str) -> tuple[str, float]:
    programme_id, _, value = text.partition("=")
    return programme_id, float(value)


def _money(value: float) -> str:
    return f"{value:,.0f} €".replace(",", ".")


def main(argv: list[str] | None = None) -> None:
    import anthropic
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("company", type=Path, help="JSON file with the company's answers")
    parser.add_argument("programmes", nargs="*", help="programme ids; all saved ones if none")
    parser.add_argument("--hours", type=float, help="hours the application takes")
    parser.add_argument("--rate", type=float, help="hourly cost in euros")
    parser.add_argument("--chance", type=_chance, help="chance of approval, e.g. 0.3-0.6")
    parser.add_argument(
        "--amount",
        type=_amount,
        action="append",
        default=[],
        metavar="ID=EUR",
        help="the amount for a programme, when its rules name none or it is a loan",
    )
    args = parser.parse_args(argv)

    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("No Anthropic key found. Set ANTHROPIC_API_KEY in .env.")
    answers = Answers.model_validate_json(args.company.read_text())
    ids = args.programmes or sorted(
        {p.stem for d in (knockout.RULES_DIR, knockout.RESEARCH_DIR) for p in d.glob("*.json")}
    )
    effort = (
        Effort(args.hours, args.rate, *args.chance)
        if None not in (args.hours, args.rate, args.chance)
        else None
    )
    amounts = dict(args.amount)
    client = anthropic.Anthropic()

    checked = []
    for programme_id, outcome in check_all(client, answers, ids):
        if isinstance(outcome, CheckStopped):
            print(f"{programme_id}: no verdict, {outcome}")
        else:
            checked.append(outcome)
    decided, links = decide_all(client, checked, effort, amounts)
    for outcome, result in decided:
        _print(outcome, result)

    if links:
        print("\nCombining grants:")
    for link in links:
        print(f"  {link.first} {link.relation} {link.second}: {link.reason}")
        for quote, place in link.quotes:
            print(f"    “{quote}” ({place})")


def _print(outcome: Outcome, result: Result) -> None:
    title = {
        "apply": "APPLY",
        "fix": "FIX THIS TO GET THIS",
        "not_worth": "NOT WORTH IT",
        "ask": "ASK FIRST",
    }[outcome.outcome]
    print(f"\n{outcome.programme_id}: {title} {result.amount}")
    if outcome.worth:
        w = outcome.worth
        print(
            f"  Worth: {_money(w.low)} to {_money(w.high)} ({w.verdict}; "
            f"{_money(w.amount)} × your chance − {_money(w.cost)} of your time)"
        )
    else:
        print("  Worth: enter --hours, --rate, --chance and the amount to see it.")
    for quote, place in outcome.rejected_by:
        print(f"  Rejected by: “{quote}” ({place})")
    for gap in outcome.gaps:
        print(f"  Gap: {gap.requirement}\n    “{gap.quote}” ({gap.place})\n  Fix: {gap.fix}")
    if outcome.outcome == "fix":
        print(f"  Unlocks: {', '.join([outcome.programme_id, *outcome.unlocks])}")
    for question in outcome.questions:
        print(f"  Ask: {question}")
    if outcome.verdict == "apply_less":
        print("  Expect less: " + "; ".join(f.reason for f in result.deciding))
    if outcome.prepare_application:
        print("  → Prepare application")


if __name__ == "__main__":
    main()
