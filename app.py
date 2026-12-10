import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

import agents
import demo
from pipeline.fake_checker import DEMO_TODAY, check
from pipeline.models import Answers, Founder, Order

load_dotenv()

MODEL = "claude-opus-5-5"

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(demo.router)
app.include_router(agents.router)
templates = Jinja2Templates(directory="templates")


# The stage twist: an earlier registration as a GbR counts as the first registration.
GBR_SINCE = date(2024, 10, 1)


@dataclass
class FormState:
    answers: Answers  # what the checker sees
    registered: date | None  # as typed; answers.first_registered also counts the GbR
    traded_as_gbr: bool


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    # Looked up on each request, so images dropped into static/img show without a restart.
    images = {p.name for p in Path("static/img").glob("*")}
    context = {"images": images, "results": check(lena())}
    return templates.TemplateResponse(request, "landing.html", context)


@app.post("/preview", response_class=HTMLResponse)
async def preview(request: Request):
    """The landing page's live example: Lena's real verdicts with one or two answers changed."""
    form = await request.form()
    answers = lena()
    if "traded_as_gbr" in form:
        answers.first_registered = GBR_SINCE
    if "order_signed" in form:
        answers.orders[0].signed = True
    return templates.TemplateResponse(request, "_preview.html", {"results": check(answers)})


def index(request: Request):
    """Lena's answers and results, shown by /check?example=lena."""
    answers = lena()
    state = FormState(answers, answers.first_registered, traded_as_gbr=False)
    return _screen(request, "index.html", state)


@app.post("/check", response_class=HTMLResponse)
async def check_answers(request: Request):
    form = await request.form()
    try:
        state = parse_form(form)
    except ValidationError as e:
        return _invalid(request, e)
    return _screen(request, "_checked.html", state, form)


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
    return _screen(request, "_founders_changed.html", state, form)


# The flow: a start step, then Lena's results or the six questions one at a time.
@app.get("/check", response_class=HTMLResponse)
def start(request: Request, example: str = ""):
    if example == "lena":
        return index(request)
    return templates.TemplateResponse(request, "start.html")


@app.get("/check/questions", response_class=HTMLResponse)
def questions(request: Request, fragment: bool = False):
    if fragment:  # the questionnaire alone, for the dialog over the landing page
        context = {"state": draft({}), "founders_url": "/check/founders", "in_dialog": True}
        return templates.TemplateResponse(request, "_questions.html", context)
    return _questions(request, draft({}))


@app.post("/check/results", response_class=HTMLResponse)
async def results(request: Request):
    form = await request.form()
    try:
        state = parse_form(form)
    except ValidationError as e:
        problems = [f"{' '.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
        return _questions(request, draft(form), problems)
    return _screen(request, "index.html", state, form, example=False)


@app.post("/check/founders", response_class=HTMLResponse)
async def questionnaire_founders(request: Request):
    form = await request.form()
    state = draft(form)
    action = form.get("founders_action", "")
    if action == "add":
        state.answers.founders.append(Founder(share_percent=0, role="", full_time=True))
    elif action.startswith("remove-"):
        state.answers.founders.pop(int(action.removeprefix("remove-")))
    return templates.TemplateResponse(
        request, "_founders.html", {"state": state, "founders_url": "/check/founders"}
    )


def draft(form: Mapping[str, str]) -> FormState:
    """The answers as typed, unchecked, so a half-filled questionnaire can be shown again."""
    founders = []
    while f"founders-{len(founders)}-share" in form:
        prefix = f"founders-{len(founders)}-"
        share = form[prefix + "share"]
        founders.append(
            Founder.model_construct(
                share_percent=float(share) if share else 0,
                role=form.get(prefix + "role", ""),
                full_time=prefix + "full_time" in form,
            )
        )
    order = None
    if form.get("order_description"):
        order = Order.model_construct(
            description=form["order_description"],
            date=form.get("order_date", ""),
            signed="order_signed" in form,
        )
    answers = Answers.model_construct(
        city=place(form),
        **{name: form.get(name, "") for name in TEXT_FIELDS},
        legal_form=form.get("legal_form", "GmbH"),
        founders=founders or [Founder(share_percent=100, role="", full_time=True)],
        orders=[order] if order else [],
        funding_approved=form.get("funding_approved", "").splitlines(),
    )
    return FormState(answers, form.get("first_registered", ""), "traded_as_gbr" in form)


TEXT_FIELDS = [
    "product",
    "customers",
    "in_use",
    "own_technology",
    "benefit",
    "costs_12_months_eur",
    "salaries_eur",
    "cash_after_orders_eur",
]


def _questions(request: Request, state: FormState, problems: Sequence[str] = ()):
    context = {"state": state, "problems": problems, "founders_url": "/check/founders"}
    return templates.TemplateResponse(request, "questions.html", context)


SCORECARD_PATH = Path("results/scorecard.json")


@app.get("/scorecard", response_class=HTMLResponse)
def scorecard(request: Request):
    """The saved run of pipeline.score: our agent and the plain chatbot against the answer key."""
    card = json.loads(SCORECARD_PATH.read_text())
    key = json.loads(Path(card["answer_key"]).read_text())
    context = {
        "card": card,
        "run_at": datetime.fromisoformat(card["run_at"]),
        "names": {p["id"]: p["name"] for p in key["programmes"]},
        # Our side is scored on the stand-in checker until the knockout engine is merged.
        "stand_in": "fake checker" in card["systems"]["ours"]["label"],
    }
    return templates.TemplateResponse(request, "scorecard.html", context)


@app.get("/status", response_class=HTMLResponse)
def status(request: Request):
    return templates.TemplateResponse(request, "status.html")


def place(form: Mapping[str, str]) -> str:
    """The rules ask whether the seat is in Munich or in which state; the form asks just that."""
    if "in_munich" in form:
        return "Munich"
    return f"Elsewhere in {form['state']}" if form.get("state") else ""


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
        city=place(form),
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


def answer_lines(state: FormState) -> list[str]:
    """One short line per question, shown while its fields are folded away."""
    a = state.answers
    registered = f"Registered {state.registered:%B %Y}" if state.registered else "Not founded yet"
    full_time = sum(f.full_time for f in a.founders)
    founders = f"{len(a.founders)} founder{'' if len(a.founders) == 1 else 's'}, " + (
        "all full-time" if full_time == len(a.founders) else f"{full_time} full-time"
    )
    product = a.product.split(" that ")[0]
    if a.own_technology:
        product += f", {a.own_technology[0].lower()}{a.own_technology[1:]}"
    salaries = f"€{a.salaries_eur:,} salaries" if a.salaries_eur else "no salaries"
    signed = "no orders"
    if a.orders:
        order = a.orders[0]
        days = (order.date - DEMO_TODAY).days
        when = {0: "today", 1: "tomorrow"}.get(days, f"on {order.date.day} {order.date:%b %Y}")
        signed = f"{order.description} order, " + ("signed" if order.signed else f"signing {when}")
    if a.funding_approved:
        signed += f", {len(a.funding_approved)} funding approved"
    return [
        f"{a.city.removeprefix('Elsewhere in ') or 'No state yet'} · {a.legal_form}",
        registered,
        founders,
        product,
        f"€{a.costs_12_months_eur:,} costs, {salaries}",
        signed[0].upper() + signed[1:],
    ]


def _screen(
    request: Request,
    template: str,
    state: FormState,
    form: Mapping[str, str] = {},
    example: bool = True,
):
    # The page sends back the verdicts it shows, so a card whose verdict flips can be highlighted.
    previous = {k.removeprefix("prev_"): v for k, v in form.items() if k.startswith("prev_")}
    done = form.getlist("done") if hasattr(form, "getlist") else []
    context = {
        "state": state,
        "results": check(state.answers, frozenset(done)),
        "lines": answer_lines(state),
        "previous": previous,
        "done": done,
        "example": example,
    }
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
        own_technology="Built on existing AI",
        benefit="Carers keep their jobs",
        costs_12_months_eur=20_000,
        salaries_eur=0,
        cash_after_orders_eur=20_000,
        orders=[
            Order(
                description="€20,000 equipment",
                date=DEMO_TODAY + timedelta(days=1),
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
