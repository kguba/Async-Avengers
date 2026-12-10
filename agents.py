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
from dataclasses import dataclass, field

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from pipeline import decide, foerderdatenbank, knockout, research
from pipeline.models import Answers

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
# The last knockout results per set of answers, so the next step doesn't pay for them again.
CHECKED: dict[str, list[decide.Checked]] = {}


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
        job.context["programmes"] = foerderdatenbank.search_programmes(
            words, state=state, max_results=30
        )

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
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs = {
                pool.submit(research.research_programme, answers, p, why): p for p, why in picks
            }
            for finished in as_completed(jobs):
                try:
                    result = finished.result()
                except Exception as error:  # one failed programme shouldn't lose the others
                    job.log.append(f"Failed {jobs[finished].title}: {error}")
                    continue
                path = knockout.RESEARCH_DIR / f"{result.programme_id}.json"
                path.write_text(result.model_dump_json(indent=2))
                done.append(result)
                job.log.append(f"Saved {result.name}: {len(result.rules)} quoted rules.")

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
        job.context.update(decided=decided, links=links, effort=effort)

    return await _start(request, "decide", run, needs=["ANTHROPIC_API_KEY"])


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
