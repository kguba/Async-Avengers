"""Open a visible browser on the founder's own computer and fill an application form from a draft.

The founder opens the online form (and logs in, if the portal asks), then lets this fill the page
they are on. Claude only matches the draft's answers to the page's fields, by id. It never
submits, never clicks a button and never touches password or file fields: the founder reviews
everything and sends it themselves.

Playwright's sync API must stay on the thread that started it, so every call runs on one worker.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from pydantic import BaseModel

from pipeline.draft import Draft
from pipeline.knockout import FALLBACK_BETA, MODEL, CheckStopped
from pipeline.models import Answers
from pipeline.research import SPEED

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "fill.md"
# Logins stay between runs; private/ is never committed.
PROFILE = ROOT / "private" / "browser"

_worker = ThreadPoolExecutor(max_workers=1)
_browser: dict = {}

# Every visible field a person would type into, with the text a person would read next to it.
# Each gets a data-autofill id, so Claude can name a field without inventing a selector.
FIELDS_JS = """() => {
  const skip = ["hidden", "submit", "button", "reset", "image", "password", "file"];
  return [...document.querySelectorAll("input, textarea, select")]
    .filter(el => !skip.includes(el.type) && !el.disabled && !el.readOnly && el.offsetParent)
    .map((el, i) => {
      el.dataset.autofill = "f" + i;
      const label = (el.labels && el.labels[0] && el.labels[0].innerText)
        || el.getAttribute("aria-label") || el.placeholder
        || (el.closest("fieldset") && el.closest("fieldset").querySelector("legend")?.innerText)
        || el.name || "";
      return {
        id: "f" + i,
        kind: el.tagName === "SELECT" ? "select" : el.type || "text",
        label: label.trim().slice(0, 200),
        options: el.tagName === "SELECT" ? [...el.options].map(o => o.text.trim()) : [],
        value: el.type === "checkbox" || el.type === "radio" ? String(el.checked) : el.value,
      };
    });
}"""


class Field(BaseModel):
    id: str
    kind: str
    label: str
    options: list[str] = []
    value: str = ""


class Value(BaseModel):
    field_id: str
    value: str  # for a checkbox or radio: "true" to tick it


class Values(BaseModel):
    values: list[Value]


def open_page(url: str, headless: bool = False) -> None:
    """Open the browser (or reuse it) at the application page."""
    _worker.submit(_open, url, headless).result()


def fill_page(client: anthropic.Anthropic, draft: Draft, answers: Answers) -> list[tuple[str, str]]:
    """Fill the page that is open now. Returns (label, value) for each field it filled."""
    return _worker.submit(_fill, client, draft, answers).result()


def close() -> None:
    """Close the browser, when the server stops."""
    _worker.submit(_close).result()


def _close() -> None:
    if "context" in _browser:
        _browser.pop("context").close()
        _browser.pop("playwright").stop()


def _open(url: str, headless: bool) -> None:
    if "context" not in _browser:
        from playwright.sync_api import sync_playwright

        playwright = sync_playwright().start()
        options = {"headless": headless, "viewport": None}
        if os.environ.get("CHROMIUM_PATH"):
            options["executable_path"] = os.environ["CHROMIUM_PATH"]
        else:
            options["channel"] = "chrome"  # the founder's own Chrome; no download needed
        try:
            context = playwright.chromium.launch_persistent_context(PROFILE, **options)
        except Exception:  # no Chrome installed: Playwright's own Chromium
            options.pop("channel", None)
            context = playwright.chromium.launch_persistent_context(PROFILE, **options)
        _browser.update(playwright=playwright, context=context)
    context = _browser["context"]
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url)
    page.bring_to_front()


def _fill(client: anthropic.Anthropic, draft: Draft, answers: Answers) -> list[tuple[str, str]]:
    context = _browser.get("context")
    if context is None or not context.pages:
        raise CheckStopped("Open the application page first.")
    page = context.pages[-1]  # the tab the founder went to last
    fields = [Field(**f) for f in page.evaluate(FIELDS_JS)]
    if not fields:
        raise CheckStopped("No form fields on this page. Go to the form itself, then fill again.")
    values = match_fields(client, fields, draft, answers)
    by_id = {f.id: f for f in fields}
    filled = []
    for value in values:
        field = by_id.get(value.field_id)
        if field is None or not value.value:
            continue
        element = page.locator(f'[data-autofill="{field.id}"]')
        if field.kind == "select":
            element.select_option(label=value.value)
        elif field.kind in ("checkbox", "radio"):
            element.set_checked(value.value.lower() == "true")
        else:
            element.fill(value.value)
        # A visible mark, so the founder sees what was filled before checking it.
        element.evaluate("el => el.style.outline = '2px solid #b4532a'")
        filled.append((field.label, value.value))
    return filled


def match_fields(
    client: anthropic.Anthropic, fields: list[Field], draft: Draft, answers: Answers
) -> list[Value]:
    listing = "\n".join(
        f"{f.id} [{f.kind}] {f.label}" + (f" options: {' | '.join(f.options)}" if f.options else "")
        for f in fields
    )
    message = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": "low"},
        **SPEED,
        output_format=Values,
        system=PROMPT.read_text(),
        messages=[
            {
                "role": "user",
                "content": f"Form fields:\n{listing}\n\nDraft:\n{draft.model_dump_json(indent=2)}"
                f"\n\nCompany:\n{answers.model_dump_json(indent=2)}",
            }
        ],
    )
    if message.stop_reason == "refusal":
        raise CheckStopped(f"Claude declined: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise CheckStopped("The answer was cut off at max_tokens.")
    ids = {f.id for f in fields}
    # A select only takes one of its own options, so nothing invented reaches the form.
    options = {f.id: f.options for f in fields if f.kind == "select"}
    return [
        v
        for v in message.parsed_output.values
        if v.field_id in ids and (v.field_id not in options or v.value in options[v.field_id])
    ]
