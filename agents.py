"""Buttons that run the real pipeline on the answers in the form: find programmes in the
Förderdatenbank, research the best ones, run the knockout check, then work out what is worth it.

Each step makes paid calls (Apify, Claude) and can take minutes, so it runs in a thread and the
page polls for its log until it is done. Jobs live in memory: a restart forgets them.
"""

import os
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

import i18n
from pipeline import (
    autofill,
    combine,
    decide,
    draft,
    fake_checker,
    foerderdatenbank,
    knockout,
    research,
)
from pipeline.models import Answers
from pipeline.research import Research

router = APIRouter(prefix="/agents")
templates = Jinja2Templates(directory="templates")

# The form's English names, spelled as the Förderdatenbank spells them.
STATES = {
    "Baden-Württemberg": "Baden-Wuerttemberg",
    "Bavaria": "Bayern",
    "Hesse": "Hessen",
    "Lower Saxony": "Niedersachsen",
    "North Rhine-Westphalia": "Nordrhein-Westfalen",
    "Rhineland-Palatinate": "Rheinland-Pfalz",
    "Saxony": "Sachsen",
    "Saxony-Anhalt": "Sachsen-Anhalt",
    "Thuringia": "Thueringen",
}


@dataclass
class Job:
    step: str
    log: list[str] = field(default_factory=list)
    done: bool = False
    error: str = ""
    context: dict = field(default_factory=dict)


JOBS: dict[str, Job] = {}
# The last knockout and decide results per set of answers: the cards read them, and the next
# step doesn't pay for them again.
CHECKED: dict[str, list[decide.Checked]] = {}
DECIDED: dict[str, tuple[dict[str, decide.Outcome], list[combine.Link]]] = {}


@dataclass
class Card(fake_checker.Result):
    """A result card from the real engine: the stand-in's card plus the quotes behind it."""

    quotes: list[tuple[str, str]] = field(default_factory=list)
    outcome: decide.Outcome | None = None
    draftable: bool = False  # rules met and researched, so an application can be drafted


def cards(answers: Answers, done: frozenset[str] = frozenset()) -> list[Card] | None:
    """The cards for these answers, or None when the real check hasn't run on them yet."""
    key = answers.model_dump_json()
    if key not in CHECKED:
        return None
    outcomes = DECIDED.get(key, ({}, []))[0]
    made = [card(r, research, done, outcomes.get(r.programme_id)) for r, research in CHECKED[key]]
    return sorted(made, key=lambda c: knockout.VERDICTS.index(c.verdict))


def card(
    result: knockout.Result,
    research: Research | None,
    done: frozenset[str] = frozenset(),
    outcome: decide.Outcome | None = None,
) -> Card:
    fixable = [f for f in result.findings if f.status == "fixable" and f.action]
    if any(f.rule.id in done for f in fixable):
        # A fix the founder ticked counts as met: the fixed order decides again, no Claude call.
        findings = [
            replace(f, status="ok") if f in fixable and f.rule.id in done else f
            for f in result.findings
        ]
        again = knockout.verdict(result.programme_id, findings)
        result = replace(result, verdict=again.verdict, deciding=again.deciding)
    name = research.name if research else result.programme_id
    url = research.source_url if research else ""
    deciding = result.deciding
    if result.closed:
        reason, quotes = result.closed.fact, [(result.closed.quote, result.closed.place)]
    elif deciding and result.verdict != "apply":
        reason, quotes = deciding[0].reason, [(f.rule.quote, f.rule.place) for f in deciding]
    else:
        reason, quotes = i18n.text("You meet the rules we checked."), []
    if result.closed:
        deadline = i18n.text("Closed")
    elif research and research.open_until:
        deadline = i18n.day(research.open_until)
    else:
        deadline = i18n.text("No date in the rules")
    # A loan's amount is borrowed, not given, so only a grant shows one.
    amount = decide.euros(result.amount) if research and research.kind == "grant" else None
    return Card(
        id=result.programme_id,
        programme=name,
        verdict=result.verdict,
        reason=reason,
        deadline=deadline,
        programme_url=url,
        source_label=f"{name}, {deciding[0].rule.place}" if deciding else name,
        source_url=url,
        amount_eur=int(amount) if amount else None,
        fixes=[fake_checker.Fix(f.rule.id, f.action, f.rule.id in done) for f in fixable],
        question="\n\n".join(result.questions) if result.verdict == "ask_first" else "",
        quotes=quotes,
        outcome=outcome,
        draftable=research is not None and result.verdict in ("apply", "apply_less"),
    )


def saved_ids() -> list[str]:
    return sorted(
        {p.stem for d in (knockout.RULES_DIR, knockout.RESEARCH_DIR) for p in d.glob("*.json")}
    )


@router.post("/find", response_class=HTMLResponse)
async def find(request: Request):
    form = await request.form()
    words, state = form.get("words", ""), _state(form)

    def run(job: Job, answers: Answers) -> None:
        job.log.append(f"Searching the Förderdatenbank for “{words}” in {state or 'all states'}…")
        found = foerderdatenbank.search_programmes(words, state=state, max_results=30)
        ranked = [(p, "") for p in found]
        # Without a Claude key the list stays in the database's order.
        if len(found) > 1 and os.environ.get("ANTHROPIC_API_KEY"):
            job.log.append(f"Found {len(found)}. Ranking them by how well they fit you…")
            ranked = research.rank_programmes(answers, found, min(10, len(found)))
            picked = {id(p) for p, _ in ranked}
            ranked += [(p, "") for p in found if id(p) not in picked]
        job.context["ranked"] = ranked

    return await _start(request, "find", run, needs=["APIFY_TOKEN"])


@router.post("/research", response_class=HTMLResponse)
async def deep_research(request: Request):
    form = await request.form()
    words, state = form.get("words", ""), _state(form)
    top = max(1, min(int(form.get("top") or 3), 10))

    def run(job: Job, answers: Answers) -> None:
        job.log.append(f"Searching the Förderdatenbank for “{words}”…")
        found = foerderdatenbank.search_programmes(words, state=state, max_results=30)
        job.log.append(f"Found {len(found)}. Picking the {top} that fit best…")
        picks = (
            research.rank_programmes(answers, found, top)
            if len(found) > top
            else [(p, "") for p in found]
        )
        job.log += [f"Picked {p.title}: {why}" for p, why in picks]
        job.log.append("Reading the official rules and others' experiences (a few minutes)…")
        knockout.RESEARCH_DIR.mkdir(parents=True, exist_ok=True)
        done = job.context.setdefault("research", [])
        with ThreadPoolExecutor(max_workers=10) as pool:
            jobs = {
                pool.submit(research.research_programme, answers, p, why): p for p, why in picks
            }
            rank = {id(p): i for i, (p, _) in enumerate(picks)}
            for finished in as_completed(jobs):
                try:
                    result = finished.result()
                except Exception as error:  # one failed programme shouldn't lose the others
                    job.log.append(f"Failed {jobs[finished].title}: {error}")
                    continue
                path = knockout.RESEARCH_DIR / f"{result.programme_id}.json"
                path.write_text(result.model_dump_json(indent=2))
                done.append((rank[id(jobs[finished])], result))
                done.sort(key=lambda pair: pair[0])
                job.log.append(f"Saved {result.name}: {len(result.rules)} quoted rules.")
        # New programmes make every earlier check incomplete.
        CHECKED.clear()
        DECIDED.clear()

    return await _start(request, "research", run, needs=["APIFY_TOKEN", "ANTHROPIC_API_KEY"])


@router.post("/knockout", response_class=HTMLResponse)
async def knockout_check(request: Request):
    def run(job: Job, answers: Answers) -> None:
        ids = saved_ids()
        job.log.append(f"Checking {len(ids)} saved programmes rule by rule…")
        checked, stopped = [], []
        for programme_id, outcome in decide.check_all(_client(), answers, ids):
            if isinstance(outcome, knockout.CheckStopped):
                stopped.append((programme_id, str(outcome)))
            else:
                checked.append(outcome)
        CHECKED[answers.model_dump_json()] = checked
        job.context.update(checked=checked, stopped=stopped)

    return await _start(request, "knockout", run, needs=["ANTHROPIC_API_KEY"])


@router.post("/decide", response_class=HTMLResponse)
async def worth_it(request: Request):
    form = await request.form()
    try:
        low, high = float(form["chance_low"]) / 100, float(form["chance_high"]) / 100
        effort = decide.Effort(float(form["hours"]), float(form["rate"]), low, high)
    except (KeyError, ValueError):
        effort = None

    def run(job: Job, answers: Answers) -> None:
        client = _client()
        checked = CHECKED.get(answers.model_dump_json())
        if checked is None:
            job.log.append("No knockout check for these answers yet, running it first…")
            checked = [
                o
                for _, o in decide.check_all(client, answers, saved_ids())
                if not isinstance(o, knockout.CheckStopped)
            ]
            CHECKED[answers.model_dump_json()] = checked
        job.log.append("Working out what is worth it and which programmes combine…")
        decided, links = decide.decide_all(client, checked, effort)
        DECIDED[answers.model_dump_json()] = ({o.programme_id: o for o, _ in decided}, links)
        urls = {r.programme_id: found.source_url for r, found in checked if found}
        job.context.update(decided=decided, links=links, effort=effort, urls=urls)

    return await _start(request, "decide", run, needs=["ANTHROPIC_API_KEY"])


@router.post("/draft", response_class=HTMLResponse)
async def draft_application(request: Request):
    programme_id = (await request.form()).get("programme_id", "")

    def run(job: Job, answers: Answers) -> None:
        _, found = knockout.load_programme(programme_id)
        checked = {r.programme_id: r for r, _ in CHECKED.get(answers.model_dump_json(), [])}
        job.log.append(f"Drafting the application for {found.name} from your answers and context…")
        job.context.update(
            draft=draft.draft_application(_client(), answers, found, checked.get(programme_id)),
            answers=answers,
            url=found.source_url,
        )

    return await _start(request, "draft", run, needs=["ANTHROPIC_API_KEY"])


@router.post("/browser/open", response_class=HTMLResponse)
async def open_browser(request: Request):
    url = (await request.form()).get("url", "").strip()

    def run(job: Job, answers: Answers) -> None:
        if not url.startswith(("https://", "http://")):
            raise ValueError("Paste the full link of the online form, starting with https://")
        job.log.append(f"Opening {url} in a browser window on this computer…")
        autofill.open_page(url)
        job.log.append("Open. Log in there if the portal asks, go to the form, then fill it.")

    return await _start(request, "open", run, needs=[])


@router.post("/browser/fill", response_class=HTMLResponse)
async def fill_browser(request: Request):
    drafted = JOBS.get((await request.form()).get("draft_job", ""))

    def run(job: Job, answers: Answers) -> None:
        if drafted is None or "draft" not in drafted.context:
            raise ValueError("The draft is gone, probably after a server restart. Draft again.")
        job.log.append("Reading the form on the open page and filling what the draft answers…")
        job.context["filled"] = autofill.fill_page(
            _client(), drafted.context["draft"], drafted.context["answers"]
        )

    return await _start(request, "fill", run, needs=["ANTHROPIC_API_KEY"])


@router.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_status(request: Request, job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        return _alert(request, "This run is gone, probably after a server restart. Start it again.")
    return templates.TemplateResponse(request, "_agent_job.html", {"id": job_id, "job": job})


async def _start(
    request: Request, step: str, run: Callable[[Job, Answers], None], needs: list[str]
):
    missing = [key for key in needs if not os.environ.get(key)]
    if missing:
        return _alert(request, f"Set {' and '.join(missing)} in .env, then restart the server.")
    # Imported here: app.py includes this router, so a top-level import would be circular.
    from app import parse_form

    try:
        answers = parse_form(await request.form()).answers
    except ValidationError as error:
        return _alert(request, f"Fix the answers first: {error.errors()[0]['msg']}")

    job_id, job = uuid.uuid4().hex, Job(step)
    JOBS[job_id] = job

    def work() -> None:
        try:
            run(job, answers)
        except Exception as error:  # shown on the page rather than lost in the server log
            job.error = f"{type(error).__name__}: {error}"
        job.done = True

    threading.Thread(target=work, daemon=True).start()
    return job_status(request, job_id)


def _state(form) -> str:
    if "in_munich" in form:
        return "Bayern"
    state = form.get("state", "")
    return STATES.get(state, state)


def _client():
    import anthropic

    return anthropic.Anthropic()


def _alert(request: Request, message: str):
    return templates.TemplateResponse(
        request, "_agent_job.html", {"id": "", "job": Job("", done=True, error=message)}
    )
