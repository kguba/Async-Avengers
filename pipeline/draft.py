"""Draft an application for one programme: an outline, answers for the form, and a checklist.

Claude writes only from the company's answers, its own context and the programme's quoted rules.
Whatever the application needs and none of those say goes to `missing`, never into the text:
a made-up number in a funding application is worse than a gap.
"""

from pathlib import Path

import anthropic
from pydantic import BaseModel

from pipeline.knockout import FALLBACK_BETA, MODEL, CheckStopped, Result
from pipeline.models import Answers
from pipeline.research import SPEED, Research

PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "draft.md"


class Section(BaseModel):
    title: str
    text: str


class FormAnswer(BaseModel):
    question: str  # as an application form would ask it
    answer: str
    based_on: str  # which answer, context sentence or rule it rests on


class Draft(BaseModel):
    language: str  # the language the application is written in, e.g. "de"
    outline: list[Section]
    form_answers: list[FormAnswer]
    checklist: list[str]  # documents and steps before sending
    missing: list[str]  # what the application needs and nobody has said yet


def draft_application(
    client: anthropic.Anthropic, answers: Answers, research: Research, result: Result | None = None
) -> Draft:
    rules = "\n\n".join(f"{r.requirement}\nQuote ({r.place}): {r.quote}" for r in research.rules)
    facts = "\n\n".join(
        f"{f.topic}: {f.fact}\nQuote ({f.place}): {f.quote}" for f in research.facts
    )
    to_mention = ""
    if result:
        notes = [*result.fixes, *result.questions, *result.to_check]
        to_mention = "\n\nOpen points from the check:\n" + "\n".join(f"- {n}" for n in notes)
    message = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": "low"},
        output_format=Draft,
        **SPEED,
        system=PROMPT.read_text(),
        messages=[
            {
                "role": "user",
                "content": f"Programme: {research.name} ({research.kind}, {research.amount})\n"
                f"Link: {research.source_url}\n\nRules:\n\n{rules}\n\nFacts:\n\n{facts}"
                f"{to_mention}\n\nCompany:\n{answers.model_dump_json(indent=2)}",
            }
        ],
    )
    if message.stop_reason == "refusal":
        raise CheckStopped(f"Claude declined: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise CheckStopped("The draft was cut off at max_tokens.")
    return message.parsed_output
