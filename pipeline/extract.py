"""Read one programme's official rules once and save each rule with its exact quote.

Call 1 lists the requirements with citations on, so every quote and page comes from the
document itself. Call 2 turns them into typed rules: citations and structured output cannot
share a request, so it only sees the quotes as plain text. It also picks the part of each quote
that states the rule; that part is kept only if it appears word for word in the cited text.

    uv run python -m pipeline.extract <programme-id> <source.pdf|source.txt>
"""

import argparse
import base64
import re
import sys
import unicodedata
from pathlib import Path
from typing import Literal

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, TypeAdapter

from pipeline.models import Rule

MODEL = "claude-opus-5-5"
# On a refusal, the API re-runs the request on the fallback model it picks for that category.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"
RULES_DIR = ROOT / "data" / "rules"


class ExtractionStopped(Exception):
    """Claude refused or was cut off, so there is nothing safe to save."""


class CitedRequirement(BaseModel):
    text: str
    quote: str
    place: str


class TypedRequirement(BaseModel):
    number: int
    requirement: str
    question: Literal[1, 2, 3, 4, 5, 6]
    excerpt: str


class TypedRequirements(BaseModel):
    requirements: list[TypedRequirement]


def extract_rules(client: anthropic.Anthropic, programme_id: str, source: Path) -> list[Rule]:
    cited = list_cited_requirements(client, source)
    typed = type_requirements(client, cited)
    return [
        Rule(
            id=f"{programme_id}-{number:02d}",
            programme_id=programme_id,
            requirement=typed[number].requirement,
            quote=trimmed_quote(item.quote, typed[number].excerpt),
            place=item.place,
            question=typed[number].question,
        )
        for number, item in enumerate(cited, start=1)
    ]


def list_cited_requirements(client: anthropic.Anthropic, source: Path) -> list[CitedRequirement]:
    content = [document_block(source), {"type": "text", "text": read_prompt("extract.md")}]
    # Streamed: a long PDF plus a long list can outlast a plain request's timeout.
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=64000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": content}],
    ) as stream:
        message = stream.get_final_message()
    check_stop(message)

    cited = []
    for text, citations in split_requirements(message.content):
        if citations:
            cited.append(
                CitedRequirement(text=text, quote=quote(citations), place=place(citations))
            )
        else:
            print(f"Dropped, no quote in the source: {text}", file=sys.stderr)
    return cited


def type_requirements(
    client: anthropic.Anthropic, cited: list[CitedRequirement]
) -> dict[int, TypedRequirement]:
    numbered = "\n\n".join(
        f"{number}. {item.text}\nQuote: {item.quote}" for number, item in enumerate(cited, start=1)
    )
    message = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": "high"},
        output_format=TypedRequirements,
        messages=[
            {
                "role": "user",
                "content": read_prompt("extract_typed.md").replace("{requirements}", numbered),
            }
        ],
    )
    check_stop(message)

    typed = {item.number: item for item in message.parsed_output.requirements}
    found = len(typed.keys() & set(range(1, len(cited) + 1)))
    if found != len(cited):
        raise ExtractionStopped(f"Typing returned {found} of {len(cited)} requirements.")
    return typed


def trimmed_quote(quote: str, excerpt: str) -> str:
    excerpt = clean(excerpt)
    if excerpt and excerpt in quote:
        return excerpt
    print(f"Kept the whole quote, excerpt not found in it: {excerpt}", file=sys.stderr)
    return quote


def clean(text: str) -> str:
    # PDF text carries raw line breaks and Symbol-font bullets (private-use characters);
    # dropping them keeps every word of the source as it is.
    text = "".join(char for char in text if unicodedata.category(char) != "Co")
    return " ".join(text.split())


def document_block(source: Path) -> dict:
    if source.suffix.lower() == ".pdf":
        data = base64.standard_b64encode(source.read_bytes()).decode()
        document = {"type": "base64", "media_type": "application/pdf", "data": data}
    else:
        document = {"type": "text", "media_type": "text/plain", "data": source.read_text()}
    return {
        "type": "document",
        "source": document,
        "title": source.name,
        "citations": {"enabled": True},
    }


def split_requirements(blocks) -> list[tuple[str, list]]:
    # The answer arrives as many text blocks. A line starting with "- " opens the next
    # requirement, and every citation until the next one belongs to it.
    items: list[tuple[list[str], list]] = []
    at_line_start = True
    for block in blocks:
        if block.type != "text":
            continue
        for index, line in enumerate(block.text.split("\n")):
            if index > 0:
                at_line_start = True
                if items:
                    items[-1][0].append(" ")
            if at_line_start and line.lstrip().startswith("- "):
                items.append(([line.lstrip()[2:]], []))
            elif items:
                items[-1][0].append(line)
            if line:
                at_line_start = False
        if items:
            items[-1][1].extend(block.citations or [])
    return [(" ".join("".join(parts).split()), citations) for parts, citations in items]


def quote(citations) -> str:
    # Keep each cited passage word for word; join separate passages as quotations do.
    passages = dict.fromkeys(clean(c.cited_text) for c in citations)
    return " […] ".join(passages)


def place(citations) -> str:
    pages = sorted(
        {
            page
            for c in citations
            if c.type == "page_location"
            # end_page_number is exclusive.
            for page in range(c.start_page_number, max(c.end_page_number, c.start_page_number + 1))
        }
    )
    if pages:
        return f"p. {pages[0]}" if len(pages) == 1 else "pp. " + ", ".join(map(str, pages))
    return ", ".join(
        f"chars {c.start_char_index}–{c.end_char_index}"
        for c in citations
        if c.type == "char_location"
    )


def check_stop(message) -> None:
    if message.stop_reason == "refusal":
        details = message.stop_details
        reason = details and (details.explanation or details.category)
        raise ExtractionStopped(f"Claude declined: {reason or 'no reason given'}")
    if message.stop_reason == "max_tokens":
        raise ExtractionStopped("The answer was cut off at max_tokens.")


def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text()


def save_rules(programme_id: str, rules: list[Rule]) -> Path:
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    path = RULES_DIR / f"{programme_id}.json"
    path.write_bytes(TypeAdapter(list[Rule]).dump_json(rules, indent=2) + b"\n")
    return path


def programme_id_arg(value: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", value):
        raise argparse.ArgumentTypeError("use a slug like kfw-startgeld")
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("programme_id", type=programme_id_arg)
    parser.add_argument("source", type=Path, help="the official rules, as a PDF or text file")
    args = parser.parse_args(argv)

    load_dotenv()
    try:
        rules = extract_rules(anthropic.Anthropic(), args.programme_id, args.source)
    except ExtractionStopped as error:
        sys.exit(f"Nothing saved: {error}")
    path = save_rules(args.programme_id, rules)
    print(f"Saved {len(rules)} rules to {path}")


if __name__ == "__main__":
    main()
