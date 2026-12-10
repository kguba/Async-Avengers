"""Temporary example logic so the first screen has something to show. It is NOT the checker:
it reads no rules and quotes nothing, it only hard-codes the results of the demo story for Lena
and the GbR twist. knockout.py replaces it behind the same route."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from pipeline.models import Answers

# The demo runs on a fixed day, so deadlines and "signing tomorrow" read the same on stage.
DEMO_TODAY = date(2026, 12, 10)

# Best first: the screen lists the cards in this order.
VERDICTS = ["apply", "apply_less", "fix_first", "ask_first", "skip"]

# Start?Zuschuss! is for companies first registered on or after this date, GbR included.
START_ZUSCHUSS_FIRST_REGISTERED_FROM = date(2025, 1, 11)
START_ZUSCHUSS_MAX_EUR = 36_000

KFW_URL = "https://www.kfw.de/067"
SAGE_URL = "https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027"
MUNICH_URL = (
    "https://stadt.muenchen.de/lhm-ms-wirtschaftsfoerderung/wirtschaftsfoerderung/"
    "angebote/impact-social-business/munich-impact-incubator.html"
)
MINISTRY_URL = (
    "https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Dossier/"
    "foerderprogramm-gemeinwohlorientierte-unternehmen.html"
)

WOMEN_TECHEU_QUESTION = (
    "Hello, we are a Munich start-up founded in March 2025, led by a woman who owns 40%. "
    "Our software helps small companies support employees who care for relatives. It builds "
    "on an existing AI model; we haven't trained our own. Does this count as deep tech for "
    "your eligibility check? If not, what would we need to develop ourselves?"
)


@dataclass
class Fix:
    id: str
    text: str
    done: bool = False


@dataclass
class BetterOption:
    """Shown on a Skip card: where to go instead."""

    name: str
    why: str
    url: str


@dataclass
class Result:
    id: str  # stable slug, so the screen can follow a card when the list re-sorts
    programme: str
    verdict: str  # one of VERDICTS
    reason: str  # one line, plain words
    deadline: str  # short, shown large
    programme_url: str
    source_label: str  # the official document the rules come from
    source_url: str
    deadline_note: str = ""
    amount_eur: int | None = None
    decides: str = ""  # who still decides, for the apply verdicts
    fixes: list[Fix] = field(default_factory=list)  # what to do first, for fix_first
    question: str = ""  # what to ask the programme, for ask_first
    better: BetterOption | None = None  # for skip


def check(answers: Answers, done_fixes: frozenset[str] = frozenset()) -> list[Result]:
    """done_fixes: ids of the fixes the founder has ticked as done."""
    results = [
        _start_zuschuss(answers),
        Result(
            id="sage-impact",
            programme="Sage Impact",
            verdict="apply",
            reason="You meet the rules we checked.",
            decides="A jury still decides.",
            deadline="15 Jan 2027",
            programme_url=SAGE_URL,
            source_label="Sage Impact programme page (VilCap)",
            source_url=SAGE_URL,
        ),
        _kfw_startgeld(answers, done_fixes),
        Result(
            id="women-techeu",
            programme="Women TechEU",
            verdict="ask_first",
            reason="It is unclear whether your product counts as deep tech.",
            question=WOMEN_TECHEU_QUESTION,
            deadline="22 Dec 2026",
            deadline_note="Eligibility check, by our own calculation. "
            "Full proposal by 14 Jan 2027.",
            programme_url="https://womentecheurope.eu/active-calls/",
            source_label="Women TechEU call (Innovate UK Business Connect)",
            source_url="https://iuk-business-connect.org.uk/opportunities/women-techeu-2026-27/",
        ),
        Result(
            id="munich-impact-incubator",
            programme="Munich Impact Incubator",
            verdict="skip",
            reason="The current round is closed.",
            deadline="Closed",
            deadline_note="Next round in 2027.",
            programme_url=MUNICH_URL,
            source_label="City of Munich",
            source_url=MUNICH_URL,
            better=BetterOption(
                "Social-Startup-Hub Bayern",
                "Free coaching, open now. No prize money.",
                "https://www.social-startup-hub.de/",
            ),
        ),
        Result(
            id="nachhaltig-wirken",
            programme="Nachhaltig wirken",
            verdict="skip",
            reason="The programme has closed for good.",
            deadline="Closed for good",
            programme_url=MINISTRY_URL,
            source_label="Federal economics ministry",
            source_url=MINISTRY_URL,
            better=BetterOption("Sage Impact", "Open until 15 January, and you fit.", SAGE_URL),
        ),
    ]
    return sorted(results, key=lambda r: VERDICTS.index(r.verdict))


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def _start_zuschuss(answers: Answers) -> Result:
    programme = dict(
        id="start-zuschuss",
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
        better = BetterOption(
            "KfW StartGeld",
            "Takes companies up to five years old. A loan, not a grant.",
            KFW_URL,
        )
        return Result(verdict="skip", reason=reason, better=better, **programme)
    half = answers.costs_12_months_eur // 2
    decides = "The programme still decides."
    if answers.salaries_eur > 0 and half >= START_ZUSCHUSS_MAX_EUR:
        return Result(
            verdict="apply",
            reason="You meet the rules we checked.",
            decides=decides,
            amount_eur=START_ZUSCHUSS_MAX_EUR,
            **programme,
        )
    return Result(
        verdict="apply_less",
        reason="It pays half of your proven costs. Paid salaries can raise it to €36,000.",
        decides=decides,
        amount_eur=half,
        **programme,
    )


def _kfw_startgeld(answers: Answers, done_fixes: frozenset[str]) -> Result:
    programme = dict(
        id="kfw-startgeld",
        programme="KfW StartGeld",
        programme_url=KFW_URL,
        source_label="KfW StartGeld leaflet (PDF)",
        source_url="https://www.kfw.de/PDF/Download-Center/F%C3%B6rderprogramme-%28Inlandsf"
        "%C3%B6rderung%29/PDF-Dokumente/6000002258_M_067_StartGeld.pdf",
    )
    if any(order.signed for order in answers.orders):
        reason = "An order is signed, so the project has started. KfW funds only new ones."
        return Result(verdict="skip", reason=reason, deadline="Too late", **programme)
    fixes = [Fix("kfw-liable", f"All {len(answers.founders)} owners agree to be liable.")]
    deadline = "No fixed date"
    note = "Apply before you sign anything."
    if answers.orders:
        order = answers.orders[0]
        text = f"Apply at your bank before you sign the {order.description} order."
        fixes.insert(0, Fix("kfw-bank", text))
        last_day = order.date - timedelta(days=1)
        deadline = "Today" if last_day <= DEMO_TODAY else _day(last_day)
        note = "No fixed date: apply before you sign."
    for fix in fixes:
        fix.done = fix.id in done_fixes
    if all(fix.done for fix in fixes):
        return Result(
            verdict="apply",
            reason="You meet the rules we checked.",
            decides="Your bank still decides.",
            deadline=deadline,
            deadline_note=note,
            fixes=fixes,
            **programme,
        )
    return Result(
        verdict="fix_first",
        reason="A low-interest loan through your bank, once these are done.",
        deadline=deadline,
        deadline_note=note,
        fixes=fixes,
        **programme,
    )
