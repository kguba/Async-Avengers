import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

import demo
from pipeline.fake_checker import check
from pipeline.models import Answers, Founder, Order

load_dotenv()

MODEL = "claude-opus-5-5"

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(demo.router)
templates = Jinja2Templates(directory="templates")


# The stage twist: an earlier registration as a GbR counts as the first registration.
GBR_SINCE = date(2024, 10, 1)


@dataclass
class FormState:
    answers: Answers  # what the checker sees
    registered: date | None  # as typed; answers.first_registered also counts the GbR
    traded_as_gbr: bool


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    answers = lena()
    state = FormState(answers, answers.first_registered, traded_as_gbr=False)
    return _screen(request, "index.html", state)


@app.post("/check", response_class=HTMLResponse)
async def check_answers(request: Request):
    try:
        state = parse_form(await request.form())
    except ValidationError as e:
        return _invalid(request, e)
    return templates.TemplateResponse(request, "_verdicts.html", {"results": check(state.answers)})


@app.post("/founders", response_class=HTMLResponse)
async def change_founders(request: Request):
    form = await request.form()
    try:
        state = parse_form(form)
    except ValidationError as e:
        # Keep the form as typed and show the problem where the verdicts go.
        return _invalid(request, e, headers={"HX-Retarget": "#verdicts"})
    founders = state.answers.founders
    action = form.get("founders_action", "")
    if action == "add":
        founders.append(Founder(share_percent=0, role="", full_time=True))
    elif action.startswith("remove-"):
        founders.pop(int(action.removeprefix("remove-")))
    return _screen(request, "_screen.html", state)


def parse_form(form: Mapping[str, str]) -> FormState:
    """Turns the posted form into Answers; pydantic converts and checks the values."""
    registered = (
        date.fromisoformat(form["first_registered"]) if form.get("first_registered") else None
    )
    traded_as_gbr = "traded_as_gbr" in form
    first_registered = registered
    if traded_as_gbr:
        first_registered = min(registered or GBR_SINCE, GBR_SINCE)
    founders = []
    while f"founders-{len(founders)}-share" in form:
        prefix = f"founders-{len(founders)}-"
        founders.append(
            Founder(
                share_percent=form[prefix + "share"],
                role=form.get(prefix + "role", ""),
                full_time=prefix + "full_time" in form,
            )
        )
    orders = []
    if form.get("order_description"):
        orders.append(
            Order(
                description=form["order_description"],
                date=form.get("order_date", ""),
                signed="order_signed" in form,
            )
        )
    answers = Answers(
        city=form.get("city", ""),
        legal_form=form.get("legal_form", ""),
        first_registered=first_registered,
        founders=founders,
        product=form.get("product", ""),
        customers=form.get("customers", ""),
        in_use=form.get("in_use", ""),
        own_technology=form.get("own_technology", ""),
        benefit=form.get("benefit", ""),
        costs_12_months_eur=form.get("costs_12_months_eur", ""),
        salaries_eur=form.get("salaries_eur", ""),
        cash_after_orders_eur=form.get("cash_after_orders_eur") or None,
        orders=orders,
        funding_approved=[
            line.strip() for line in form.get("funding_approved", "").splitlines() if line.strip()
        ],
    )
    return FormState(answers, registered, traded_as_gbr)


def _screen(request: Request, template: str, state: FormState):
    context = {"state": state, "results": check(state.answers)}
    return templates.TemplateResponse(request, template, context)


def _invalid(request: Request, error: ValidationError, headers: dict[str, str] | None = None):
    problems = [f"{' '.join(str(part) for part in e['loc'])}: {e['msg']}" for e in error.errors()]
    return templates.TemplateResponse(
        request, "_invalid.html", {"problems": problems}, headers=headers
    )


def lena() -> Answers:
    """Lena from the demo story in INTENT.md, invented: the answers the form starts with."""
    return Answers(
        city="Munich",
        legal_form="GmbH",
        first_registered=date(2025, 3, 1),
        founders=[
            Founder(share_percent=40, role="CEO", full_time=True),
            Founder(share_percent=30, role="CTO", full_time=True),
            Founder(share_percent=30, role="COO", full_time=True),
        ],
        product="Software that helps small companies keep employees who care for a parent",
        customers="Small companies",
        in_use="Works and is sold to four small companies",
        own_technology="None: built on existing AI",
        benefit="Carers keep their jobs",
        costs_12_months_eur=20_000,
        salaries_eur=0,
        cash_after_orders_eur=20_000,
        orders=[
            Order(
                description="€20,000 equipment",
                date=date.today() + timedelta(days=1),
                signed=False,
            )
        ],
        funding_approved=[],
    )


# A plain def runs in FastAPI's thread pool, so the blocking Claude call doesn't stall the server.
@app.post("/connection", response_class=HTMLResponse)
def check_connection(request: Request):
    # The SDK only fails on a missing key once a request is sent, with a generic TypeError.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return _status(request, False, "No API key found. Copy .env.example to .env and set it.")
    try:
        reply = anthropic.Anthropic().messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        )
    except anthropic.AuthenticationError:
        return _status(request, False, "The API key in .env was rejected.")
    except anthropic.APIConnectionError:
        return _status(request, False, "Cannot reach the Claude API. Check the network.")
    except anthropic.APIStatusError as e:
        return _status(request, False, f"Claude API error {e.status_code}: {e.message}")
    text = "".join(block.text for block in reply.content if block.type == "text")
    return _status(request, True, f"Connected to {reply.model}: {text}")


def _status(request: Request, ok: bool, message: str):
    return templates.TemplateResponse(request, "_connection.html", {"ok": ok, "message": message})
