"""Deep research: pick the Förderdatenbank programmes that fit a company best, then read each
one's official rules on the web and return every requirement with its exact quote.

Reading uses web fetch with citations, so quotes come from the fetched documents. Citations and
structured output can't share a request, so a second call turns the cited report into typed
data, and any quote that isn't in the cited text is set aside as unverified.
"""

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from pipeline import foerderdatenbank
from pipeline.models import Answers, Rule

MODEL = "claude-opus-5-5"
PROMPTS = Path(__file__).parent.parent / "prompts"
# Refused requests are re-run on a fallback model chosen by the API.
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
WEB_TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 5},
    {
        "type": "web_fetch_20260318",
        "name": "web_fetch",
        "max_uses": 8,
        "citations": {"enabled": True},
    },
]


class Pick(BaseModel):
    number: int
    why: str


class Ranking(BaseModel):
    picks: list[Pick]


class Requirement(BaseModel):
    requirement: str
    quote: str
    place: str
    question: int = Field(ge=1, le=6)


class Fact(BaseModel):
    topic: Literal["amount", "deadline", "effort", "combining", "other"]
    fact: str
    quote: str
    place: str


class Findings(BaseModel):
    name: str
    kind: Literal["grant", "loan", "guarantee", "equity", "other"]
    amount: str
    open_until: date | None
    requirements: list[Requirement]
    facts: list[Fact]
    not_stated: list[str]


class Research(BaseModel):
    programme_id: str
    source_url: str
    why_picked: str
    name: str
    kind: str
    amount: str
    open_until: date | None
    rules: list[Rule]
    facts: list[Fact]
    not_stated: list[str]
    unverified: list[str]  # quotes not found in the fetched sources, kept out of rules and facts
    fetched: list[str]


def rank_programmes(
    answers: Answers, programmes: list[foerderdatenbank.Programme], top: int = 10
) -> list[tuple[foerderdatenbank.Programme, str]]:
    """The `top` programmes that fit best, best first, each with one sentence on why."""
    listing = "\n\n".join(
        f"{i}. {p.title} ({p.state or p.level})\n{p.summary}\nWho is funded: {p.who_is_funded}"
        for i, p in enumerate(programmes, 1)
    )
    response = _client().beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "medium"},
        system=_prompt("rank").replace("{top}", str(top)),
        messages=[
            {
                "role": "user",
                "content": f"Company:\n{answers.model_dump_json(indent=2)}\n\n"
                f"Programmes:\n\n{listing}",
            }
        ],
        output_format=Ranking,
        **FALLBACK,
    )
    _check(response)
    picks = [p for p in response.parsed_output.picks if 1 <= p.number <= len(programmes)]
    return [(programmes[p.number - 1], p.why) for p in picks[:top]]


def research_programme(
    answers: Answers, programme: foerderdatenbank.Programme, why_picked: str = ""
) -> Research:
    """Read the programme's official rules on the web and return them with exact quotes."""
    report, quotes, fetched = _read_rules(answers, programme)
    response = _client().beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "medium"},
        system=_prompt("structure"),
        messages=[{"role": "user", "content": report}],
        output_format=Findings,
        **FALLBACK,
    )
    _check(response)
    findings = response.parsed_output

    programme_id = programme.source_url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".xml")
    unverified = [
        f"{item.quote} ({item.place})"
        for item in [*findings.requirements, *findings.facts]
        if not _is_quoted(item.quote, quotes)
    ]
    rules = [
        Rule(id=f"{programme_id}-{n}", programme_id=programme_id, **r.model_dump())
        for n, r in enumerate((r for r in findings.requirements if _is_quoted(r.quote, quotes)), 1)
    ]
    return Research(
        programme_id=programme_id,
        source_url=programme.source_url,
        why_picked=why_picked,
        name=findings.name,
        kind=findings.kind,
        amount=findings.amount,
        open_until=findings.open_until,
        rules=rules,
        facts=[f for f in findings.facts if _is_quoted(f.quote, quotes)],
        not_stated=findings.not_stated,
        unverified=unverified,
        fetched=fetched,
    )


def _read_rules(
    answers: Answers, programme: foerderdatenbank.Programme
) -> tuple[str, list[str], list[str]]:
    """The cited report as plain text, every cited quote, and the URLs fetched."""
    messages = [
        {
            "role": "user",
            "content": f"Programme: {programme.title}\nLink: {programme.source_url}\n"
            f"Level: {programme.level} {programme.state}\nSummary: {programme.summary}\n"
            f"Who is funded: {programme.who_is_funded}\n\n"
            f"Company:\n{answers.model_dump_json(indent=2)}",
        }
    ]
    blocks, container = [], {}
    # The server pauses long tool loops; resending the paused turn resumes it.
    for _ in range(6):
        with _client().beta.messages.stream(
            model=MODEL,
            max_tokens=64000,
            output_config={"effort": "high"},
            system=_prompt("research"),
            messages=messages,
            tools=WEB_TOOLS,
            **container,
            **FALLBACK,
        ) as stream:
            response = stream.get_final_message()
        _check(response, allow_pause=True)
        blocks += response.content
        # The web tools filter results in a code container; a resumed turn must reuse it.
        if response.container:
            container = {"container": response.container.id}
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
    else:
        raise RuntimeError(f"Research on {programme.title} was still running after 6 turns.")

    report, quotes, fetched = [], [], []
    for block in blocks:
        if block.type == "web_fetch_tool_result" and block.content.type == "web_fetch_result":
            fetched.append(block.content.url)
        if block.type != "text":
            continue
        report.append(block.text)
        for citation in block.citations or []:
            quotes.append(citation.cited_text)
            where = getattr(citation, "start_page_number", None)
            place = f"{citation.document_title or 'source'}" + (f", p. {where}" if where else "")
            report.append(f' [quote: "{citation.cited_text}" ({place})]')
    return "".join(report), quotes, fetched


def _is_quoted(quote: str, quotes: list[str]) -> bool:
    """True if every part of the quote, split at ellipses, is in one of the cited texts."""
    cited = [_normalise(q) for q in quotes]
    parts = [_normalise(p) for p in re.split(r"\.\.\.|…|\[\.\.\.\]", quote)]
    return all(any(part in text for text in cited) for part in parts if part)


def _normalise(text: str) -> str:
    text = re.sub(r"[“”„«»\"']", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _check(response, allow_pause: bool = False) -> None:
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The answer hit the token limit and is incomplete.")
    if response.stop_reason == "pause_turn" and not allow_pause:
        raise RuntimeError("The answer paused before it was finished.")


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("company", help="JSON file with the company's answers")
    parser.add_argument("words", nargs="*", help="search words for the Förderdatenbank")
    parser.add_argument("--state", default="", help='e.g. "Bayern"')
    parser.add_argument("--candidates", type=int, default=30, help="programmes to fetch")
    parser.add_argument("--top", type=int, default=10, help="programmes to research")
    parser.add_argument("--out", default="results/research", help="folder for the results")
    args = parser.parse_args()

    answers = Answers.model_validate_json(Path(args.company).read_text())
    found = foerderdatenbank.search_programmes(
        " ".join(args.words), state=args.state, max_results=args.candidates
    )
    print(f"Förderdatenbank: {len(found)} programmes", file=sys.stderr)
    picks = (
        rank_programmes(answers, found, args.top)
        if len(found) > args.top
        else [(p, "") for p in found]
    )
    for programme, why in picks:
        print(f"- {programme.title}: {why}", file=sys.stderr)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [(p, pool.submit(research_programme, answers, p, why)) for p, why in picks]
        for programme, job in jobs:
            try:
                research = job.result()
            except Exception as error:  # one failed programme shouldn't lose the others
                print(f"FAILED {programme.title}: {error}", file=sys.stderr)
                continue
            path = out / f"{research.programme_id}.json"
            path.write_text(research.model_dump_json(indent=2))
            print(
                f"{research.name}: {len(research.rules)} rules, {len(research.facts)} facts, "
                f"{len(research.unverified)} unverified -> {path}"
            )


if __name__ == "__main__":
    main()
