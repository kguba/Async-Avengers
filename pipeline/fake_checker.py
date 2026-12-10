"""Temporary example logic so the first screen has something to show. It is NOT the checker:
it reads no rules and quotes nothing, it only hard-codes the results of the demo story for Lena
and the GbR twist. knockout.py replaces it behind the same route."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from pipeline.models import Answers

# Best first: the screen lists the cards in this order.
VERDICTS = ["apply", "apply_less", "fix_first", "ask_first", "skip"]

# Start?Zuschuss! is for companies first registered on or after this date, GbR included.
START_ZUSCHUSS_FIRST_REGISTERED_FROM = date(2025, 1, 11)
START_ZUSCHUSS_MAX_EUR = 36_000

MUNICH_URL = (
    "https://stadt.muenchen.de/lhm-ms-wirtschaftsfoerderung/wirtschaftsfoerderung/"
    "angebote/impact-social-business/munich-impact-incubator.html"
)
MINISTRY_URL = (
    "https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Dossier/"
    "foerderprogramm-gemeinwohlorientierte-unternehmen.html"
)


@dataclass
class Result:
    programme: str
    verdict: str  # one of VERDICTS
    reason: str  # one line, plain words
    deadline: str  # short, shown large
    programme_url: str
    source_label: str  # the official document the rules come from
    source_url: str
    deadline_note: str = ""
    amount: str = ""
    fixes: list[str] = field(default_factory=list)  # what to do first, for fix_first
    question: str = ""  # what to ask the programme, for ask_first


def check(answers: Answers) -> list[Result]:
    results = [
        _start_zuschuss(answers),
        Result(
            programme="Sage Impact",
            verdict="apply",
            reason="Nothing in your answers rules you out.",
            deadline="15 Jan 2027",
            programme_url="https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027",
            source_label="Sage Impact programme page (VilCap)",
            source_url="https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027",
        ),
        _kfw_startgeld(answers),
        Result(
            programme="Women TechEU",
            verdict="ask_first",
            reason="It is unclear whether your product counts as deep tech.",
            question="Does our product count as deep tech for this call?",
            deadline="22 Dec 2026",
            deadline_note="Eligibility check, by our own calculation. "
            "Full proposal by 14 Jan 2027.",
            programme_url="https://womentecheurope.eu/active-calls/",
            source_label="Women TechEU call (Innovate UK Business Connect)",
            source_url="https://iuk-business-connect.org.uk/opportunities/women-techeu-2026-27/",
        ),
        Result(
            programme="Munich Impact Incubator",
            verdict="skip",
            reason="The current round is closed.",
            deadline="Closed",
            deadline_note="Next round in 2027.",
            programme_url=MUNICH_URL,
            source_label="City of Munich",
            source_url=MUNICH_URL,
        ),
        Result(
            programme="Nachhaltig wirken",
            verdict="skip",
            reason="The programme has closed for good.",
            deadline="Closed for good",
            programme_url=MINISTRY_URL,
            source_label="Federal economics ministry",
            source_url=MINISTRY_URL,
        ),
    ]
    return sorted(results, key=lambda r: VERDICTS.index(r.verdict))


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def _start_zuschuss(answers: Answers) -> Result:
    programme = dict(
        programme="Start?Zuschuss!",
        deadline="10 Jan 2027",
        deadline_note="By 12:00 noon.",
        programme_url="https://www.gruenderland.bayern/en/support-for-your-idea/"
        "translate-to-english-startzuschuss",
        source_label="Start?Zuschuss! FAQ (PDF)",
        source_url="https://www.gruenderland.bayern/fileadmin/user_upload/gruenderlandportal/"
        "Finanzierung_Foerderung/Start_Zuschuss/FAQs-StartZuschuss.pdf",
    )
    registered = answers.first_registered
    if registered and registered < START_ZUSCHUSS_FIRST_REGISTERED_FROM:
        reason = f"Your first registration, on {_day(registered)}, is before 11 Jan 2025."
        return Result(verdict="skip", reason=reason, **programme)
    half = answers.costs_12_months_eur // 2
    if answers.salaries_eur > 0 and half >= START_ZUSCHUSS_MAX_EUR:
        reason = "It pays half of your proven costs, up to €36,000."
        return Result(verdict="apply", reason=reason, amount="€36,000", **programme)
    reason = "It pays half of your proven costs. Paid salaries can raise it to €36,000."
    return Result(verdict="apply_less", reason=reason, amount=f"€{half:,}", **programme)


def _kfw_startgeld(answers: Answers) -> Result:
    programme = dict(
        programme="KfW StartGeld",
        programme_url="https://www.kfw.de/067",
        source_label="KfW StartGeld leaflet (PDF)",
        source_url="https://www.kfw.de/PDF/Download-Center/F%C3%B6rderprogramme-%28Inlandsf"
        "%C3%B6rderung%29/PDF-Dokumente/6000002258_M_067_StartGeld.pdf",
    )
    if any(order.signed for order in answers.orders):
        reason = "An order is signed, so the project has started. KfW funds only new ones."
        return Result(verdict="skip", reason=reason, deadline="Too late", **programme)
    fixes = [f"All {len(answers.founders)} owners agree to be liable."]
    deadline = "No fixed date"
    note = "Apply before you sign anything."
    if answers.orders:
        order = answers.orders[0]
        fixes.insert(0, f"Apply at your bank before you sign the {order.description} order.")
        last_day = order.date - timedelta(days=1)
        deadline = "Today" if last_day <= date.today() else _day(last_day)
        note = "No fixed date: apply before you sign."
    return Result(
        verdict="fix_first",
        reason="A low-interest loan through your bank, once these are done.",
        deadline=deadline,
        deadline_note=note,
        fixes=fixes,
        **programme,
    )
