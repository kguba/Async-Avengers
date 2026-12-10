"""The plain chatbot we measure against: the same model, one prompt, the six answers and the
programme names with their links. No rules, no pipeline, no tools."""

from typing import Literal

import anthropic
from pydantic import BaseModel

from pipeline.extract import FALLBACK_BETA, MODEL, check_stop, read_prompt
from pipeline.models import Answers

VerdictName = Literal["skip", "ask_first", "fix_first", "apply_reduced", "apply"]


class ProgrammeVerdict(BaseModel):
    programme_id: str
    verdict: VerdictName
    why: str


class BaselineAnswer(BaseModel):
    verdicts: list[ProgrammeVerdict]


def ask(
    client: anthropic.Anthropic,
    answers: Answers,
    programmes: list[dict],
    today: str,
    notes: str = "",
) -> tuple[dict[str, str], dict[str, int]]:
    """Returns the verdict per programme id and the tokens the call used."""
    listed = "\n".join(f"- {p['id']}: {p['name']} ({p['url']})" for p in programmes)
    prompt = (
        read_prompt("baseline.md")
        .replace("{today}", today)
        .replace("{answers}", answers.model_dump_json(indent=2))
        .replace("{notes}", f"\n{notes}\n" if notes else "")
        .replace("{programmes}", listed)
    )
    message = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        # Medium is this model's default, so it is what a chatbot user gets.
        output_config={"effort": "medium"},
        output_format=BaselineAnswer,
        messages=[{"role": "user", "content": prompt}],
    )
    check_stop(message)
    usage = {
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
    }
    return {v.programme_id: v.verdict for v in message.parsed_output.verdicts}, usage
