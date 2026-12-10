"""Find which programmes can run together, which block each other, and which one opens the next.

Claude reads only the quoted official facts on combining that the research agent saved, and
names them by id, so every quote shown is the saved one. A link without a valid quoted fact is
dropped: combining is shown only where a rule says so.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel

from pipeline.knockout import FALLBACK_BETA, MODEL, CheckStopped
from pipeline.research import SPEED, Fact, Research

PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "combine.md"


class LinkCheck(BaseModel):
    first: str
    second: str
    relation: Literal["together", "blocks", "opens", "unclear"]
    fact_ids: list[str]
    reason: str


class LinkChecks(BaseModel):
    links: list[LinkCheck]


@dataclass
class Link:
    first: str
    second: str
    relation: str  # together, blocks, opens (first opens second) or unclear
    reason: str
    quotes: list[tuple[str, str]]  # (quote, place)


def combine(client: anthropic.Anthropic, programmes: list[Research]) -> list[Link]:
    facts: dict[str, tuple[str, Fact]] = {
        f"{p.programme_id}#{i}": (p.programme_id, fact)
        for p in programmes
        for i, fact in enumerate(p.facts)
        if fact.topic == "combining"
    }
    if len(programmes) < 2 or not facts:
        return []
    listing = (
        "\n\n".join(f"{p.programme_id}: {p.name} ({p.kind}, {p.amount})" for p in programmes)
        + "\n\nFacts on combining:\n\n"
        + "\n\n".join(
            f"{fact_id} ({programme_id}): {fact.fact}\nQuote ({fact.place}): {fact.quote}"
            for fact_id, (programme_id, fact) in facts.items()
        )
    )
    message = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": "low"},
        **SPEED,
        output_format=LinkChecks,
        system=PROMPT.read_text(),
        messages=[{"role": "user", "content": f"Programmes:\n\n{listing}"}],
    )
    if message.stop_reason == "refusal":
        raise CheckStopped(f"Claude declined: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise CheckStopped("The answer was cut off at max_tokens.")

    ids = {p.programme_id for p in programmes}
    links = []
    for check in message.parsed_output.links:
        pair = {check.first, check.second}
        # Every fact must exist and belong to one of the two programmes it links.
        cited = [facts[f] for f in check.fact_ids if f in facts and facts[f][0] in pair]
        if len(pair) < 2 or not pair <= ids or not cited or len(cited) < len(check.fact_ids):
            continue
        quotes = [(fact.quote, fact.place) for _, fact in cited]
        links.append(Link(check.first, check.second, check.relation, check.reason, quotes))
    return links
