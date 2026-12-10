"""Temporary example logic so the first screen has something to show. It is NOT the checker:
it reads no rules and quotes nothing, it only hard-codes the results of the demo story for Lena
and the GbR twist. knockout.py replaces it behind the same route."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from pipeline.models import Answers

# Worst first: the screen sorts the cards in this order.
VERDICTS = ["skip", "ask_first", "fix_first", "apply_less", "apply"]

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
    reason: str
    deadline: str
    programme_url: str
    source_label: str  # the official document the rules come from
    source_url: str
    amount: str = ""
    fixes: list[str] = field(default_factory=list)  # what to do first, for fix_first


def check(answers: Answers) -> list[Result]:
    results = [
        _start_zuschuss(answers),
        Result(
            programme="Sage Impact",
            verdict="apply",
            reason="Nothing in your answers rules you out.",
            deadline="Apply by 15 January 2027",
            programme_url="https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027",
            source_label="Sage Impact programme page (VilCap)",
            source_url="https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027",
        ),
        _kfw_startgeld(answers),
        Result(
            programme="Women TechEU",
            verdict="ask_first",
            reason="Ask whether your product counts as deep tech. "
            f"Your own technology: {answers.own_technology}.",
            deadline="Eligibility check by 22 December 2026 (our own calculation), "
            "full proposal by 14 January 2027",
            programme_url="https://womentecheurope.eu/active-calls/",
            source_label="Women TechEU call (Innovate UK Business Connect)",
            source_url="https://iuk-business-connect.org.uk/opportunities/women-techeu-2026-27/",
        ),
        Result(
            programme="Munich Impact Incubator",
            verdict="skip",
            reason="The current round is closed.",
            deadline="Closed, next round in 2027",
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
    return f"{d.day} {d:%B %Y}"


def _start_zuschuss(answers: Answers) -> Result:
    programme = dict(
        programme="Start?Zuschuss!",
        deadline="Apply by 10 January 2027, 12:00",
        programme_url="https://www.gruenderland.bayern/en/support-for-your-idea/"
        "translate-to-english-startzuschuss",
        source_label="Start?Zuschuss! FAQ (PDF)",
        source_url="https://www.gruenderland.bayern/fileadmin/user_upload/gruenderlandportal/"
        "Finanzierung_Foerderung/Start_Zuschuss/FAQs-StartZuschuss.pdf",
    )
    registered = answers.first_registered
    if registered and registered < START_ZUSCHUSS_FIRST_REGISTERED_FROM:
        reason = f"Your first registration, on {_day(registered)}, is before 11 January 2025."
        return Result(verdict="skip", reason=reason, **programme)
    half = answers.costs_12_months_eur // 2
    if answers.salaries_eur > 0 and half >= START_ZUSCHUSS_MAX_EUR:
        reason = "It pays half of your proven costs, up to €36,000."
        return Result(verdict="apply", reason=reason, amount="€36,000", **programme)
    reason = (
        f"It pays half of proven costs, and you plan €{answers.costs_12_months_eur:,}. "
        "Paying salaries can raise it to €36,000."
    )
    return Result(verdict="apply_less", reason=reason, amount=f"About €{half:,} now", **programme)


def _kfw_startgeld(answers: Answers) -> Result:
    programme = dict(
        programme="KfW StartGeld",
        programme_url="https://www.kfw.de/067",
        source_label="KfW StartGeld leaflet (PDF)",
        source_url="https://www.kfw.de/PDF/Download-Center/F%C3%B6rderprogramme-%28Inlandsf"
        "%C3%B6rderung%29/PDF-Dokumente/6000002258_M_067_StartGeld.pdf",
    )
    if any(order.signed for order in answers.orders):
        reason = "An order is already signed, so the project has started. KfW funds only new ones."
        return Result(
            verdict="skip",
            reason=reason,
            deadline="No fixed date: apply before signing",
            **programme,
        )
    fixes = [f"All {len(answers.founders)} owners agree to be liable."]
    deadline = "No fixed date: apply before you sign anything"
    if answers.orders:
        order = answers.orders[0]
        fixes.insert(0, f"Apply at your bank before you sign the {order.description} order.")
        last_day = order.date - timedelta(days=1)
        by = "today" if last_day <= date.today() else _day(last_day)
        deadline = f"No fixed date: apply before you sign, so by {by}"
    return Result(
        verdict="fix_first",
        reason="Possible if you do these first.",
        deadline=deadline,
        fixes=fixes,
        **programme,
    )
