"""Temporary example logic so the first screen has something to show. It is NOT the checker:
it reads no rules and quotes nothing, it only hard-codes the results of the demo story for Lena
and the GbR twist. knockout.py replaces it behind the same route."""

from dataclasses import dataclass
from datetime import date

from pipeline.models import Answers

# Worst first: the screen sorts the cards in this order.
VERDICTS = ["skip", "ask_first", "fix_first", "apply_less", "apply"]

# Start?Zuschuss! is for companies first registered on or after this date, GbR included.
START_ZUSCHUSS_FIRST_REGISTERED_FROM = date(2025, 1, 11)
START_ZUSCHUSS_MAX_EUR = 36_000


@dataclass
class Result:
    programme: str
    verdict: str  # one of VERDICTS
    reason: str
    amount: str
    source_label: str
    source_url: str


def check(answers: Answers) -> list[Result]:
    results = [
        _start_zuschuss(answers),
        Result(
            "Sage Impact",
            "apply",
            "Nothing in your answers rules you out.",
            "",
            "Sage Impact programme page (VilCap)",
            "https://vilcap.com/programs/sage-impact-entrepreneurship-europe-2027",
        ),
        _kfw_startgeld(answers),
        Result(
            "Women TechEU",
            "ask_first",
            "Ask whether your product counts as deep tech. "
            f"Your own technology: {answers.own_technology}.",
            "",
            "Women TechEU call (Innovate UK Business Connect)",
            "https://iuk-business-connect.org.uk/opportunities/women-techeu-2026-27/",
        ),
        Result(
            "Munich Impact Incubator",
            "skip",
            "The current round is closed.",
            "",
            "City of Munich",
            "https://stadt.muenchen.de/lhm-ms-wirtschaftsfoerderung/wirtschaftsfoerderung/"
            "angebote/impact-social-business/munich-impact-incubator.html",
        ),
        Result(
            "Nachhaltig wirken",
            "skip",
            "The programme has closed for good.",
            "",
            "Federal economics ministry",
            "https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Dossier/"
            "foerderprogramm-gemeinwohlorientierte-unternehmen.html",
        ),
    ]
    return sorted(results, key=lambda r: VERDICTS.index(r.verdict))


def _start_zuschuss(answers: Answers) -> Result:
    source = (
        "Start?Zuschuss! FAQ (PDF)",
        "https://www.gruenderland.bayern/fileadmin/user_upload/gruenderlandportal/"
        "Finanzierung_Foerderung/Start_Zuschuss/FAQs-StartZuschuss.pdf",
    )
    registered = answers.first_registered
    if registered and registered < START_ZUSCHUSS_FIRST_REGISTERED_FROM:
        on = f"{registered.day} {registered:%B %Y}"
        reason = f"Your first registration, on {on}, is before 11 January 2025."
        return Result("Start?Zuschuss!", "skip", reason, "", *source)
    half = answers.costs_12_months_eur // 2
    if answers.salaries_eur > 0 and half >= START_ZUSCHUSS_MAX_EUR:
        reason = "It pays half of your proven costs, up to €36,000."
        return Result("Start?Zuschuss!", "apply", reason, "€36,000", *source)
    reason = (
        f"It pays half of proven costs, and you plan €{answers.costs_12_months_eur:,}. "
        "Paying salaries can raise it to €36,000."
    )
    return Result("Start?Zuschuss!", "apply_less", reason, f"About €{half:,} now", *source)


def _kfw_startgeld(answers: Answers) -> Result:
    source = (
        "KfW StartGeld leaflet (PDF)",
        "https://www.kfw.de/PDF/Download-Center/F%C3%B6rderprogramme-%28Inlandsf%C3%B6rderung"
        "%29/PDF-Dokumente/6000002258_M_067_StartGeld.pdf",
    )
    owners = f"All {len(answers.founders)} owners must agree to be liable."
    if any(order.signed for order in answers.orders):
        reason = "An order is already signed, so the project has started. KfW funds only new ones."
        return Result("KfW StartGeld", "skip", reason, "", *source)
    if answers.orders:
        order = answers.orders[0]
        reason = f"Apply at your bank before you sign the {order.description} order. {owners}"
        return Result("KfW StartGeld", "fix_first", reason, "", *source)
    return Result("KfW StartGeld", "apply", f"Apply at your bank. {owners}", "", *source)
