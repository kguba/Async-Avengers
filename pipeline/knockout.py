"""Check a company's six answers against one programme's saved rules and give a verdict.

Claude only judges each rule against the answers and explains it. The verdict comes from fixed
code, in the order the team agreed: a clear stop means Skip, a missing answer or an unclear rule
means Ask first, a step the company can take means Fix first, a rule that lowers the money means
Apply but expect less, and otherwise Apply. Claude names rules only by id, so every quote shown
is the saved one, word for word.

When the research agent has saved a programme, its rules are used and its quoted official facts
(amount, deadline, combining) go to Claude as context; a quoted deadline that has passed means
Skip. What others report (forums, Reddit) is passed through for the screen but never sent to
Claude, because a verdict may only rest on the official rules.

    uv run python -m pipeline.knockout data/companies/lena.json [programme-id ...]
"""

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel, TypeAdapter

from pipeline.models import Answers, Rule
from pipeline.research import Experience, Fact, Research

# Sonnet: Lena's check in about 11 s, against 14 s on Opus, at half the price.
MODEL = "claude-sonnet-5-5"
# On a refusal, the API re-runs the request on the fallback model it picks for that category.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = ROOT / "data" / "rules"
RESEARCH_DIR = ROOT / "results" / "research"
PROMPT = ROOT / "prompts" / "knockout.md"

Status = Literal["ok", "stops", "fixable", "partly", "missing", "unclear", "check_yourself"]

# Best first, as the screen lists them.
VERDICTS = ["apply", "apply_less", "fix_first", "ask_first", "skip"]

# The first status found in this order decides; check_yourself and ok never change a verdict.
DECIDING = [
    ("stops", "skip"),
    ("missing", "ask_first"),
    ("unclear", "ask_first"),
    ("fixable", "fix_first"),
    ("partly", "apply_less"),
]


class RuleCheck(BaseModel):
    rule_id: str
    status: Status
    reason: str
    action: str  # the fix, the question or what to check; empty for ok


class RuleChecks(BaseModel):
    checks: list[RuleCheck]


@dataclass
class Finding:
    rule: Rule
    status: str
    reason: str
    action: str


@dataclass
class Result:
    programme_id: str
    verdict: str  # one of VERDICTS
    deciding: list[Finding]  # the rules that set the verdict, empty for apply
    fixes: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    to_check: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    amount: str = ""
    closed: Fact | None = None  # the quoted deadline, when it has passed
    experiences: list[Experience] = field(default_factory=list)  # unofficial, never decides


class CheckStopped(Exception):
    """Claude refused or was cut off, so there is no verdict to show."""


def load_rules(programme_id: str) -> list[Rule]:
    path = RULES_DIR / f"{programme_id}.json"
    return TypeAdapter(list[Rule]).validate_json(path.read_bytes())


def load_programme(programme_id: str) -> tuple[list[Rule], Research | None]:
    """The research agent's result if there is one, else the rules extracted by hand."""
    path = RESEARCH_DIR / f"{programme_id}.json"
    if path.exists():
        research = Research.model_validate_json(path.read_bytes())
        return research.rules, research
    return load_rules(programme_id), None


def check_programme(
    client: anthropic.Anthropic,
    answers: Answers,
    rules: list[Rule],
    today: date,
    research: Research | None = None,
) -> Result:
    programme_id = rules[0].programme_id if rules else research.programme_id
    closed = passed_deadline(research, today)
    if not rules and not closed:
        raise CheckStopped("No verified rules saved for this programme. Run the research again.")
    if closed:
        result = Result(programme_id=programme_id, verdict="skip", deciding=[], closed=closed)
    else:
        facts = research.facts if research else []
        result = verdict(programme_id, judge_rules(client, answers, rules, today, facts))
    if research:
        result.amount = research.amount
        result.experiences = research.experiences
    return result


def passed_deadline(research: Research | None, today: date) -> Fact | None:
    # The date alone is the model's reading; only a quoted deadline fact may close a programme.
    if not research or not research.open_until or research.open_until >= today:
        return None
    return next((f for f in research.facts if f.topic == "deadline"), None)


def judge_rules(
    client: anthropic.Anthropic,
    answers: Answers,
    rules: list[Rule],
    today: date,
    facts: list[Fact] = (),
) -> list[Finding]:
    listing = "\n\n".join(
        f"{r.id} (question {r.question}): {r.requirement}\nQuote ({r.place}): {r.quote}"
        for r in rules
    )
    if facts:
        listing += "\n\nOfficial facts about the programme, for context only:\n\n" + "\n\n".join(
            f"{f.topic}: {f.fact}\nQuote ({f.place}): {f.quote}" for f in facts
        )
    message = client.beta.messages.parse(
        model=MODEL,
        # Above about 16,000 the SDK refuses a request that isn't streamed.
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        # Each rule is a short judgement against a quote; low effort answers much sooner.
        output_config={"effort": "low"},
        output_format=RuleChecks,
        system=PROMPT.read_text(),
        messages=[
            {
                "role": "user",
                "content": [
                    # The rules stay the same while the answers change, so they are cached.
                    {
                        "type": "text",
                        "text": f"Rules:\n\n{listing}",
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": f"Today: {today.isoformat()}\n\n"
                        f"Answers:\n{answers.model_dump_json(indent=2)}",
                    },
                ],
            }
        ],
    )
    if message.stop_reason == "refusal":
        raise CheckStopped(f"Claude declined: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise CheckStopped("The answer was cut off at max_tokens.")

    checks = {c.rule_id: c for c in message.parsed_output.checks}
    findings = []
    for rule in rules:
        check = checks.get(rule.id)
        if check is None:
            # A rule Claude skipped is not a pass: ask rather than say Apply.
            check = RuleCheck(
                rule_id=rule.id,
                status="unclear",
                reason="This rule was not checked.",
                action=f"Check this rule yourself: {rule.requirement}",
            )
        findings.append(Finding(rule, check.status, check.reason, check.action))
    return findings


def verdict(programme_id: str, findings: list[Finding]) -> Result:
    result = Result(programme_id=programme_id, verdict="apply", deciding=[], findings=findings)
    for status, outcome in DECIDING:
        deciding = [f for f in findings if f.status == status]
        if deciding and result.verdict == "apply":
            result.verdict, result.deciding = outcome, deciding
    result.fixes = [f.action for f in findings if f.status == "fixable" and f.action]
    result.questions = [
        f.action for f in findings if f.status in ("missing", "unclear") and f.action
    ]
    result.to_check = [f.action for f in findings if f.status == "check_yourself" and f.action]
    return result


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("company", type=Path, help="JSON file with the company's answers")
    parser.add_argument("programmes", nargs="*", help="programme ids; all in data/rules if none")
    args = parser.parse_args(argv)

    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("No Anthropic key found. Set ANTHROPIC_API_KEY in .env.")
    answers = Answers.model_validate_json(args.company.read_text())
    ids = args.programmes or sorted(
        {p.stem for d in (RULES_DIR, RESEARCH_DIR) for p in d.glob("*.json")}
    )
    client = anthropic.Anthropic()

    def run(programme_id: str) -> Result:
        rules, research = load_programme(programme_id)
        return check_programme(client, answers, rules, date.today(), research)

    with ThreadPoolExecutor(max_workers=10) as pool:
        for programme_id, job in [(p, pool.submit(run, p)) for p in ids]:
            try:
                result = job.result()
            except CheckStopped as error:
                print(f"{programme_id}: no verdict, {error}")
                continue
            print(f"\n{programme_id}: {result.verdict.upper()} {result.amount}")
            if result.closed:
                print(f"  closed: \u201c{result.closed.quote}\u201d ({result.closed.place})")
            for f in result.deciding:
                print(f"  {f.status}: {f.reason}\n    “{f.rule.quote}” ({f.rule.place})")
            for label, items in [
                ("Fix", result.fixes),
                ("Ask", result.questions),
                ("Check", result.to_check),
            ]:
                for item in items:
                    print(f"  {label}: {item}")
            for e in result.experiences:
                print(f"  Others report ({e.topic}, unofficial): {e.summary} {e.source}")


if __name__ == "__main__":
    main()
