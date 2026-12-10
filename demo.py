"""UI prototype for the demo story. Hard-coded example data from the story draft: rules are
paraphrased, not yet checked against official sources, and no Claude call is made."""

from dataclasses import dataclass

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/demo")
templates = Jinja2Templates(directory="templates")


@dataclass
class Facts:
    female_founder: bool = True
    deep_tech: bool = False
    founder_year: int = 2
    order_signed: bool = False
    paid_salaries: bool = False
    gbr_since_2024: bool = False


@dataclass
class Card:
    id: str
    name: str
    kind: str
    verdict: str  # apply | fix | skip
    headline: str
    rule: str
    money: str = ""
    fix: str = ""
    changed: bool = False


def check(f: Facts) -> list[Card]:
    cards = [
        Card(
            "women-techeu",
            "Women TechEU",
            "EU grant",
            "skip" if not f.deep_tech else "apply",
            "Wants deep tech. Using AI isn't enough." if not f.deep_tech else "Deep tech fits.",
            "Funds female-led deep-tech start-ups.",
        ),
        Card(
            "munich-impact",
            "Munich Impact Incubator",
            "Programme",
            "skip" if f.founder_year > 1 else "apply",
            "Full-time founders must be in their first year."
            if f.founder_year > 1
            else "First-year founders qualify.",
            "Full-time founders in their first year after founding.",
        ),
        Card(
            "nachhaltig-wirken",
            "Nachhaltig wirken",
            "Grant",
            "skip",
            "Closed for good in April.",
            "Programme ended in April.",
        ),
        Card(
            "sage-impact",
            "Sage Impact",
            "Grant",
            "apply",
            "$10,000–50,000 for software that helps small companies. Apply by 15 January.",
            "Software for small businesses. Deadline 15 January.",
            money="$10k–50k",
        ),
        Card(
            "kfw-startgeld",
            "KfW StartGeld",
            "Loan",
            "skip" if f.order_signed else "apply",
            "Too late: the order is already signed."
            if f.order_signed
            else "Apply before signing the equipment order. All three founders are liable.",
            "Apply before the project starts. Signing an order counts as starting.",
        ),
    ]
    costs = 72_000 if f.paid_salaries else 20_000
    if f.gbr_since_2024:
        startzuschuss = Card(
            "start-zuschuss",
            "Start?Zuschuss!",
            "Grant",
            "skip",
            "The first registration counts: trading as a GbR since October 2024 rules it out.",
            "The company's first registration decides eligibility.",
        )
    elif f.paid_salaries:
        startzuschuss = Card(
            "start-zuschuss",
            "Start?Zuschuss!",
            "Grant",
            "apply",
            f"Pays half of €{costs:,} in proven costs.",
            "Pays 50% of real, proven costs.",
            money=f"€{costs // 2:,}",
        )
    else:
        startzuschuss = Card(
            "start-zuschuss",
            "Start?Zuschuss!",
            "Grant",
            "fix",
            f"Pays half of proven costs: only €{costs:,} today, so €{costs // 2:,}.",
            "Pays 50% of real, proven costs.",
            money=f"€{costs // 2:,}",
            fix="Plan paid salaries from April: €72,000 of costs, so €36,000.",
        )
    cards.append(startzuschuss)
    order = {"apply": 0, "fix": 1, "skip": 2}
    return sorted(cards, key=lambda c: order[c.verdict])


def _render(request: Request, name: str, f: Facts, previous: dict[str, str]):
    cards = check(f)
    for card in cards:
        card.changed = card.id in previous and previous[card.id] != card.verdict
    worth = [c for c in cards if c.verdict == "apply"]
    grant = next(c for c in cards if c.id == "start-zuschuss")
    connected = any(c.id == "kfw-startgeld" and c.verdict == "apply" for c in cards) and any(
        c.id == "start-zuschuss" and c.verdict != "skip" for c in cards
    )
    context = {
        "facts": f,
        "cards": cards,
        "worth": worth,
        "grant": grant,
        "connected": connected,
    }
    return templates.TemplateResponse(request, name, context)


@router.get("", response_class=HTMLResponse)
def page(request: Request):
    return _render(request, "demo/page.html", Facts(), {})


@router.post("/check", response_class=HTMLResponse)
async def recheck(
    request: Request,
    female_founder: bool = Form(False),
    deep_tech: bool = Form(False),
    founder_year: int = Form(2),
    order_signed: bool = Form(False),
    paid_salaries: bool = Form(False),
    gbr_since_2024: bool = Form(False),
):
    form = await request.form()
    # The previous verdicts travel with the form, so a flipped card can be highlighted.
    previous = {k[5:]: str(v) for k, v in form.items() if k.startswith("prev_")}
    facts = Facts(
        female_founder, deep_tech, founder_year, order_signed, paid_salaries, gbr_since_2024
    )
    return _render(request, "demo/_results.html", facts, previous)


@router.get("/scorecard", response_class=HTMLResponse)
def scorecard(request: Request):
    return templates.TemplateResponse(request, "demo/_scorecard.html")
