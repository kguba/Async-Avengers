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
import i18n
from pipeline import autofill, research
from pipeline.fake_checker import DEMO_TODAY, check
from pipeline.models import Answers, Founder, Order

load_dotenv()
if os.environ.get("FAST_MODE") == "0":
    research.SPEED.clear()

MODEL = "claude-opus-5-5"

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(demo.router)
app.include_router(agents.router)
# A browser opened for filling a form closes with the server.
app.router.on_shutdown.append(autofill.close)
templates = Jinja2Templates(directory="templates")
# Cookies are shared by every port on a host, so a name of our own and no expiry: German lasts
# only while this browser stays open, and an old year-long "lang" cookie no longer applies.
LANG_COOKIE = "vorab_lang"


@app.middleware("http")
async def language(request: Request, call_next):
    """English unless ?lang=de or the language cookie says German; ?lang= also sets the cookie."""
    chosen = request.query_params.get("lang")
    saved = request.cookies.get(LANG_COOKIE)
    i18n.lang.set(chosen if chosen in i18n.LANGS else saved if saved in i18n.LANGS else "en")
    response = await call_next(request)
    if chosen in i18n.LANGS:
        response.set_cookie(LANG_COOKIE, chosen, samesite="lax")
    return response


def lang_url(request: Request, language: str) -> str:
    """The same page in the other language; a posted page goes to the start instead."""
    if request.method != "GET":
        return f"/check?lang={language}"
    url = request.url.include_query_params(lang=language)
    return f"{url.path}?{url.query}"


# The routers share base.html, so their template environments need the same helpers.
for env in (templates.env, demo.templates.env, agents.templates.env):
    env.globals.update(
        t=i18n.t, lang=i18n.lang.get, money=i18n.money, day=i18n.day, lang_url=lang_url
    )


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
    language = i18n.lang.get()
    context = {"images": images, "results": check(lena(language), language=language)}
    return templates.TemplateResponse(request, "landing.html", context)


@app.post("/preview", response_class=HTMLResponse)
async def preview(request: Request):
    """The landing page's live example: Lena's real verdicts with one or two answers changed."""
    form = await request.form()
    language = i18n.lang.get()
    answers = lena(language)
    if "traded_as_gbr" in form:
        answers.first_registered = GBR_SINCE
    if "order_signed" in form:
        answers.orders[0].signed = True
    results = check(answers, language=language)
    return templates.TemplateResponse(request, "_preview.html", {"results": results})


def index(request: Request):
    """Lena's answers and results, shown by /check?example=lena."""
    answers = lena(i18n.lang.get())
    state = FormState(answers, answers.first_registered, traded_as_gbr=False)
    return _screen(request, "index.html", state)


@app.post("/check", response_class=HTMLResponse)
async def check_answers(request: Request):
    form = await request.form()
    try:
        state = parse_form(form)
    except InvalidAnswers as e:
        return _invalid(request, e.errors)
    return _screen(request, "_checked.html", state, form)


@app.post("/founders", response_class=HTMLResponse)
async def change_founders(request: Request):
    form = await request.form()
    try:
        state = parse_form(form)
    except InvalidAnswers as e:
        # Keep the form as typed and show the problem where the verdicts go.
        return _invalid(request, e.errors, headers={"HX-Retarget": "#verdicts"})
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
    except InvalidAnswers as e:
        errors = e.errors
        return _questions(request, draft(form), errors)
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
        context=form.get("context", ""),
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


def _questions(request: Request, state: FormState, errors: Sequence[dict] = ()):
    context = {
        "state": state,
        "problems": i18n.problems(errors),
        "open_step": i18n.first_step(errors),
        "invalid": invalid_fields(errors),
        "founders_url": "/check/founders",
    }
    return templates.TemplateResponse(request, "questions.html", context)


SCORECARD_PATH = Path("results/scorecard.json")


# Worst case first: a dead end missed costs the founder the most.
VERDICT_ORDER = ["skip", "fix_first", "ask_first", "apply", "apply_reduced"]


def verdict_scores(key: dict, system: dict) -> dict[str, tuple[int, int, int]]:
    """Right verdicts per expected verdict: lowest and highest over the runs, out of how many."""
    runs = []
    for run in system["runs"]:
        tally: dict[str, tuple[int, int]] = {}
        for case in key["cases"]:
            for programme_id, expected in case["expected"].items():
                right, of = tally.get(expected, (0, 0))
                hit = run["verdicts"].get(case["id"], {}).get(programme_id) == expected
                tally[expected] = (right + hit, of + 1)
        runs.append(tally)
    return {
        verdict: (
            min(r[verdict][0] for r in runs),
            max(r[verdict][0] for r in runs),
            runs[0][verdict][1],
        )
        for verdict in VERDICT_ORDER
        if verdict in runs[0]
    }


def costly_applies(key: dict, system: dict) -> tuple[int, int]:
    """How often a system said apply where the right answer was skip or fix first, out of how
    many such answers over all runs: the mistake that costs a founder weeks or the money."""
    said = [
        run["verdicts"].get(case["id"], {}).get(programme_id) in ("apply", "apply_reduced")
        for run in system["runs"]
        for case in key["cases"]
        for programme_id, expected in case["expected"].items()
        if expected in ("skip", "fix_first")
    ]
    return sum(said), len(said)


def story_answers(key: dict, systems: dict) -> list[tuple[str, str, dict[str, list[str]]]]:
    """The demo story's case (the answer key's first): each programme's right verdict and what
    every run of each system said."""
    case = key["cases"][0]
    return [
        (
            programme_id,
            expected,
            {
                name: [
                    run["verdicts"].get(case["id"], {}).get(programme_id, "")
                    for run in system["runs"]
                ]
                for name, system in systems.items()
            },
        )
        for programme_id, expected in case["expected"].items()
    ]


def case_hits(key: dict, system: dict) -> list[int]:
    """For every case and programme in the answer key, how many runs got its verdict right,
    best first: the page draws one square per case."""
    hits = [
        sum(
            run["verdicts"].get(case["id"], {}).get(programme_id) == expected
            for run in system["runs"]
        )
        for case in key["cases"]
        for programme_id, expected in case["expected"].items()
    ]
    return sorted(hits, reverse=True)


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
        "hits": {name: case_hits(key, system) for name, system in card["systems"].items()},
        "costly": {name: costly_applies(key, system) for name, system in card["systems"].items()},
        # The chatbot's costly answers first: they are the point of the comparison.
        "story": sorted(
            story_answers(key, card["systems"]),
            key=lambda row: (
                -sum(
                    given in ("apply", "apply_reduced") and row[1] in ("skip", "fix_first")
                    for given in row[2]["baseline"]
                )
            ),
        ),
        "by_verdict": {
            name: verdict_scores(key, system) for name, system in card["systems"].items()
        },
        # Where our agent leads most first, so the table opens on the clearest difference.
        "order": sorted(
            card["systems"]["ours"]["per_programme"],
            key=lambda p: (
                card["systems"]["baseline"]["per_programme"][p]["max"]
                - card["systems"]["ours"]["per_programme"][p]["min"]
            ),
        ),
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


class InvalidAnswers(ValueError):
    """Every problem in the posted answers at once, as pydantic-style error dicts."""

    def __init__(self, errors: list[dict]):
        super().__init__(errors)
        self.errors = errors


REQUIRED_TEXT = ["product", "customers", "in_use", "own_technology", "benefit"]
MONEY = ["costs_12_months_eur", "salaries_eur", "cash_after_orders_eur"]


def _problem(loc: tuple, kind: str, value: str) -> dict:
    return {"loc": loc, "type": kind, "input": value}


def parse_form(form: Mapping[str, str]) -> FormState:
    """Turns the posted form into Answers; pydantic converts and checks the values, and this adds
    what it cannot see: answers left empty, negative amounts, an order without a description."""
    errors = []
    if not form.get("state") and "in_munich" not in form:
        errors.append(_problem(("city",), "missing", ""))
    errors += [_problem((n,), "missing", "") for n in REQUIRED_TEXT if not form.get(n, "").strip()]
    for name in MONEY:
        try:
            negative = int(form.get(name) or 0) < 0
        except ValueError:
            negative = False  # pydantic names it as not a whole number
        if negative:
            errors.append(_problem((name,), "negative", form[name]))
    registered = None
    if form.get("first_registered"):
        try:
            registered = date.fromisoformat(form["first_registered"])
        except ValueError:
            errors.append(_problem(("first_registered",), "date_parsing", form["first_registered"]))
    traded_as_gbr = "traded_as_gbr" in form
    first_registered = registered
    if traded_as_gbr:
        first_registered = min(registered or GBR_SINCE, GBR_SINCE)
    founders = []
    while f"founders-{len(founders)}-share" in form:
        prefix = f"founders-{len(founders)}-"
        founders.append(
            {
                "share_percent": form[prefix + "share"],
                "role": form.get(prefix + "role", "").strip(),
                "full_time": prefix + "full_time" in form,
            }
        )
    if not founders:
        errors.append(_problem(("founders",), "missing", ""))
    errors += [
        _problem(("founders", i, "role"), "missing", "")
        for i, f in enumerate(founders)
        if not f["role"]
    ]
    orders = []
    if form.get("order_description"):
        orders.append(
            {
                "description": form["order_description"],
                "date": form.get("order_date", ""),
                "signed": "order_signed" in form,
            }
        )
    elif form.get("order_date") or "order_signed" in form:
        # A date or a tick without the order itself would otherwise be dropped without a word.
        errors.append(_problem(("orders", 0, "description"), "missing", ""))
    try:
        answers = Answers(
            city=place(form),
            legal_form=form.get("legal_form", ""),
            first_registered=first_registered,
            founders=founders,
            **{name: form.get(name, "").strip() for name in REQUIRED_TEXT},
            costs_12_months_eur=form.get("costs_12_months_eur", ""),
            salaries_eur=form.get("salaries_eur", ""),
            cash_after_orders_eur=form.get("cash_after_orders_eur") or None,
            orders=orders,
            funding_approved=[
                line.strip()
                for line in form.get("funding_approved", "").splitlines()
                if line.strip()
            ],
            context=form.get("context", "").strip(),
        )
    except ValidationError as e:
        errors += e.errors()
    if errors:
        raise InvalidAnswers(errors)
    return FormState(answers, registered, traded_as_gbr)


def invalid_fields(errors: list[dict]) -> list[str]:
    """The form names of the answers with a problem, so their fields can be marked."""
    names = []
    for e in errors:
        loc = e["loc"]
        if loc[0] == "founders" and len(loc) == 3:
            names.append(f"founders-{loc[1]}-{'share' if loc[2] == 'share_percent' else loc[2]}")
        elif loc[0] == "orders" and len(loc) == 3:
            names.append(f"order_{loc[2]}")
        else:
            names.append("state" if loc[0] == "city" else loc[0])
    return names


def warnings(state: FormState) -> list[str]:
    """Answers that are allowed but look wrong: shown above the verdicts, never blocking them."""
    a, text = state.answers, i18n.text
    found = []
    if state.registered and state.registered > DEMO_TODAY:
        found.append(text("2. The registration date is in the future."))
    total = sum(f.share_percent for f in a.founders)
    if round(total, 2) != 100:
        found.append(
            text("3. The founders' shares add up to {total} %, not 100 %.", total=f"{total:g}")
        )
    if a.salaries_eur > a.costs_12_months_eur:
        found.append(text("5. Salaries are higher than all costs; salaries are part of the costs."))
    if any(o.date < DEMO_TODAY and not o.signed for o in a.orders):
        found.append(text("6. The signing date has passed, but the order is not marked as signed."))
    return found


def answer_lines(state: FormState) -> list[str]:
    """One short line per question, shown while its fields are folded away."""
    a = state.answers
    text = i18n.text
    german = i18n.lang.get() == "de"
    registered = (
        text("Registered {month}", month=i18n.month(state.registered))
        if state.registered
        else text("Not founded yet")
    )
    full_time = sum(f.full_time for f in a.founders)
    count = text("1 founder") if len(a.founders) == 1 else text("{n} founders", n=len(a.founders))
    founders = f"{count}, " + (
        text("all full-time")
        if full_time == len(a.founders)
        else text("{n} full-time", n=full_time)
    )
    # German capitalises nouns, so the technology keeps its case after a dot instead of a comma.
    product = a.product.split(", die " if german else " that ")[0]
    if a.own_technology and german:
        product += f" · {a.own_technology}"
    elif a.own_technology:
        product += f", {a.own_technology[0].lower()}{a.own_technology[1:]}"
    salaries = (
        text("{amount} salaries", amount=i18n.money(a.salaries_eur))
        if a.salaries_eur
        else text("no salaries")
    )
    signed = text("no orders")
    if a.orders:
        order = a.orders[0]
        days = (order.date - DEMO_TODAY).days
        when = {0: text("signing today"), 1: text("signing tomorrow")}.get(
            days, text("signing on {day}", day=i18n.day(order.date))
        )
        signed = text("{description} order", description=order.description) + ", "
        signed += text("signed") if order.signed else when
    if a.funding_approved:
        n = len(a.funding_approved)
        signed += ", " + (
            text("1 funding approved") if n == 1 else text("{n} funding approved", n=n)
        )
    place = a.city.removeprefix("Elsewhere in ")
    return [
        f"{text(place) if place else text('No state yet')} · {text(a.legal_form)}",
        registered,
        founders,
        product,
        text("{amount} costs", amount=i18n.money(a.costs_12_months_eur)) + f", {salaries}",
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
    # Your own company is checked by the real engine; Lena stays on the stand-in for the stage.
    example = example and "real" not in form
    results = (
        check(state.answers, frozenset(done), language=i18n.lang.get())
        if example
        else agents.cards(state.answers, frozenset(done))
    )
    context = {
        "state": state,
        "results": results or [],
        "pending": results is None,
        # Asked for by "Save and run the check"; arriving runs nothing, so context comes first.
        "autostart": "run" in form,
        "lines": answer_lines(state),
        "warnings": warnings(state),
        "previous": previous,
        "done": done,
        "example": example,
    }
    return templates.TemplateResponse(request, template, context)


def _invalid(request: Request, errors: list[dict], headers: dict[str, str] | None = None):
    return templates.TemplateResponse(
        request,
        "_invalid.html",
        {"problems": i18n.problems(errors), "invalid": invalid_fields(errors)},
        headers=headers,
    )


def lena(language: str = "en") -> Answers:
    """Lena from the demo story in INTENT.md, invented: the answers the form starts with."""
    if language == "de":
        texts = dict(
            product="Software, die kleinen Unternehmen hilft, Beschäftigte zu halten, "
            "die einen Elternteil pflegen",
            customers="Kleine Unternehmen",
            in_use="Funktioniert und wird an vier kleine Unternehmen verkauft",
            own_technology="Basiert auf bestehender KI",
            benefit="Pflegende behalten ihren Job",
            order="Ausstattung für 20.000 €",
        )
    else:
        texts = dict(
            product="Software that helps small companies keep employees who care for a parent",
            customers="Small companies",
            in_use="Works and is sold to four small companies",
            own_technology="Built on existing AI",
            benefit="Carers keep their jobs",
            order="€20,000 equipment",
        )
    return Answers(
        city="Munich",
        legal_form="GmbH",
        first_registered=date(2025, 3, 1),
        founders=[
            Founder(share_percent=40, role="CEO", full_time=True),
            Founder(share_percent=30, role="CTO", full_time=True),
            Founder(share_percent=30, role="COO", full_time=True),
        ],
        product=texts["product"],
        customers=texts["customers"],
        in_use=texts["in_use"],
        own_technology=texts["own_technology"],
        benefit=texts["benefit"],
        costs_12_months_eur=20_000,
        salaries_eur=0,
        cash_after_orders_eur=20_000,
        orders=[
            Order(
                description=texts["order"],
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
        return _status(
            request, False, i18n.text("No API key found. Copy .env.example to .env and set it.")
        )
    try:
        reply = anthropic.Anthropic().messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        )
    except anthropic.AuthenticationError:
        return _status(request, False, i18n.text("The API key in .env was rejected."))
    except anthropic.APIConnectionError:
        return _status(request, False, i18n.text("Cannot reach the Claude API. Check the network."))
    except anthropic.APIStatusError as e:
        error = i18n.text(
            "Claude API error {code}: {message}", code=e.status_code, message=e.message
        )
        return _status(request, False, error)
    text = "".join(block.text for block in reply.content if block.type == "text")
    return _status(
        request, True, i18n.text("Connected to {model}: {reply}", model=reply.model, reply=text)
    )


def _status(request: Request, ok: bool, message: str):
    return templates.TemplateResponse(request, "_connection.html", {"ok": ok, "message": message})
