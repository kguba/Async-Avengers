"""Temporary example logic so the first screen has something to show. It is NOT the checker:
it reads no rules and quotes nothing, it only hard-codes the results of the demo story for Lena
and the GbR twist. knockout.py replaces it behind the same route."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from i18n import day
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
WOMEN_TECHEU_QUESTION_DE = (
    "Guten Tag, wir sind ein Münchner Start-up, gegründet im März 2025 und geführt von einer "
    "Frau, die 40 % der Anteile hält. Unsere Software hilft kleinen Unternehmen, Beschäftigte zu "
    "unterstützen, die Angehörige pflegen. Sie baut auf einem bestehenden KI-Modell auf; ein "
    "eigenes haben wir nicht trainiert. Gilt das für Ihre Eignungsprüfung als Deep Tech? Falls "
    "nicht: Was müssten wir selbst entwickeln?"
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


def check(
    answers: Answers, done_fixes: frozenset[str] = frozenset(), language: str = "en"
) -> list[Result]:
    """done_fixes: ids of the fixes the founder has ticked as done. language: "en" or "de"."""

    def say(en: str, de: str) -> str:
        return de if language == "de" else en

    results = [
        _start_zuschuss(answers, language),
        Result(
            id="sage-impact",
            programme="Sage Impact",
            verdict="apply",
            reason=say("You meet the rules we checked.", "Sie erfüllen die geprüften Regeln."),
            decides=say("A jury still decides.", "Die Entscheidung trifft am Ende eine Jury."),
            deadline=say("15 Jan 2027", "15. Jan. 2027"),
            programme_url=SAGE_URL,
            source_label=say(
                "Sage Impact programme page (VilCap)", "Sage Impact: Programmseite (VilCap)"
            ),
            source_url=SAGE_URL,
        ),
        _kfw_startgeld(answers, done_fixes, language),
        Result(
            id="women-techeu",
            programme="Women TechEU",
            verdict="ask_first",
            reason=say(
                "It is unclear whether your product counts as deep tech.",
                "Unklar ist, ob Ihr Produkt als Deep Tech gilt.",
            ),
            question=say(WOMEN_TECHEU_QUESTION, WOMEN_TECHEU_QUESTION_DE),
            deadline=say("22 Dec 2026", "22. Dez. 2026"),
            deadline_note=say(
                "Eligibility check, by our own calculation. Full proposal by 14 Jan 2027.",
                "Frist für die Eignungsprüfung, nach unserer Berechnung. "
                "Vollständiger Antrag bis zum 14. Jan. 2027.",
            ),
            programme_url="https://womentecheurope.eu/active-calls/",
            source_label=say(
                "Women TechEU call (Innovate UK Business Connect)",
                "Women TechEU: Ausschreibung (Innovate UK Business Connect)",
            ),
            source_url="https://iuk-business-connect.org.uk/opportunities/women-techeu-2026-27/",
        ),
        Result(
            id="munich-impact-incubator",
            programme="Munich Impact Incubator",
            verdict="skip",
            reason=say("The current round is closed.", "Die aktuelle Runde ist geschlossen."),
            deadline=say("Closed", "Geschlossen"),
            deadline_note=say("Next round in 2027.", "Nächste Runde 2027."),
            programme_url=MUNICH_URL,
            source_label=say("City of Munich", "Landeshauptstadt München"),
            source_url=MUNICH_URL,
            better=BetterOption(
                "Social-Startup-Hub Bayern",
                say(
                    "Free coaching, open now. No prize money.",
                    "Kostenloses Coaching, Bewerbung jetzt möglich. Kein Preisgeld.",
                ),
                "https://www.social-startup-hub.de/",
            ),
        ),
        Result(
            id="nachhaltig-wirken",
            programme="Nachhaltig wirken",
            verdict="skip",
            reason=say("The programme has closed for good.", "Das Programm ist endgültig beendet."),
            deadline=say("Closed for good", "Endgültig beendet"),
            programme_url=MINISTRY_URL,
            source_label=say("Federal economics ministry", "Bundeswirtschaftsministerium"),
            source_url=MINISTRY_URL,
            better=BetterOption(
                "Sage Impact",
                say(
                    "Open until 15 January, and you fit.",
                    "Offen bis zum 15. Januar, und Sie erfüllen die Voraussetzungen.",
                ),
                SAGE_URL,
            ),
        ),
    ]
    return sorted(results, key=lambda r: VERDICTS.index(r.verdict))


def _start_zuschuss(answers: Answers, language: str) -> Result:
    def say(en: str, de: str) -> str:
        return de if language == "de" else en

    programme = dict(
        id="start-zuschuss",
        programme="Start?Zuschuss!",
        deadline=say("10 Jan 2027", "10. Jan. 2027"),
        deadline_note=say("By 12:00 noon.", "Bis 12 Uhr mittags."),
        programme_url="https://www.gruenderland.bayern/en/support-for-your-idea/"
        "translate-to-english-startzuschuss",
        source_label="Start?Zuschuss! FAQ (PDF)",
        source_url="https://www.gruenderland.bayern/fileadmin/user_upload/gruenderlandportal/"
        "Finanzierung_Foerderung/Start_Zuschuss/FAQs-StartZuschuss.pdf",
    )
    registered = answers.first_registered
    if registered and registered < START_ZUSCHUSS_FIRST_REGISTERED_FROM:
        reason = say(
            f"Your first registration, on {day(registered, 'en')}, is before 11 Jan 2025.",
            f"Ihre erste Anmeldung am {day(registered, 'de')} liegt vor dem 11. Jan. 2025.",
        )
        better = BetterOption(
            "KfW StartGeld",
            say(
                "Takes companies up to five years old. A loan, not a grant.",
                "Für Unternehmen bis fünf Jahre nach der Gründung. Ein Darlehen, kein Zuschuss.",
            ),
            KFW_URL,
        )
        return Result(verdict="skip", reason=reason, better=better, **programme)
    half = answers.costs_12_months_eur // 2
    decides = say(
        "The programme still decides.", "Die Entscheidung trifft am Ende der Programmträger."
    )
    if answers.salaries_eur > 0 and half >= START_ZUSCHUSS_MAX_EUR:
        return Result(
            verdict="apply",
            reason=say("You meet the rules we checked.", "Sie erfüllen die geprüften Regeln."),
            decides=decides,
            amount_eur=START_ZUSCHUSS_MAX_EUR,
            **programme,
        )
    return Result(
        verdict="apply_less",
        reason=say(
            "It pays half of your proven costs. Paid salaries can raise it to €36,000.",
            "Gefördert wird die Hälfte Ihrer nachgewiesenen Kosten. "
            "Gezahlte Gehälter können den Betrag auf bis zu 36.000 € erhöhen.",
        ),
        decides=decides,
        amount_eur=half,
        **programme,
    )


def _kfw_startgeld(answers: Answers, done_fixes: frozenset[str], language: str) -> Result:
    def say(en: str, de: str) -> str:
        return de if language == "de" else en

    programme = dict(
        id="kfw-startgeld",
        programme="KfW StartGeld",
        programme_url=KFW_URL,
        source_label=say("KfW StartGeld leaflet (PDF)", "KfW StartGeld: Merkblatt (PDF)"),
        source_url="https://www.kfw.de/PDF/Download-Center/F%C3%B6rderprogramme-%28Inlandsf"
        "%C3%B6rderung%29/PDF-Dokumente/6000002258_M_067_StartGeld.pdf",
    )
    if any(order.signed for order in answers.orders):
        reason = say(
            "An order is signed, so the project has started. KfW funds only new ones.",
            "Eine Bestellung ist unterschrieben, das Vorhaben hat also schon begonnen. "
            "Die KfW fördert nur neue Vorhaben.",
        )
        return Result(
            verdict="skip", reason=reason, deadline=say("Too late", "Zu spät"), **programme
        )
    owners = len(answers.founders)
    fixes = [
        Fix(
            "kfw-liable",
            say(
                f"All {owners} owners agree to be liable.",
                "Der Gesellschafter erklärt sich zur Haftung bereit."
                if owners == 1
                else f"Alle {owners} Gesellschafter erklären sich zur Haftung bereit.",
            ),
        )
    ]
    deadline = say("No fixed date", "Kein fester Termin")
    note = say(
        "Apply before you sign anything.", "Stellen Sie den Antrag, bevor Sie etwas unterschreiben."
    )
    if answers.orders:
        order = answers.orders[0]
        text = say(
            f"Apply at your bank before you sign the {order.description} order.",
            "Stellen Sie den Antrag bei Ihrer Bank, bevor Sie die Bestellung "
            f"„{order.description}“ unterschreiben.",
        )
        fixes.insert(0, Fix("kfw-bank", text))
        last_day = order.date - timedelta(days=1)
        deadline = say("Today", "Heute") if last_day <= DEMO_TODAY else day(last_day, language)
        note = say(
            "No fixed date: apply before you sign.",
            "Kein fester Termin: Stellen Sie den Antrag vor der Unterschrift.",
        )
    for fix in fixes:
        fix.done = fix.id in done_fixes
    if all(fix.done for fix in fixes):
        return Result(
            verdict="apply",
            reason=say("You meet the rules we checked.", "Sie erfüllen die geprüften Regeln."),
            decides=say("Your bank still decides.", "Die Entscheidung trifft am Ende Ihre Bank."),
            deadline=deadline,
            deadline_note=note,
            fixes=fixes,
            **programme,
        )
    return Result(
        verdict="fix_first",
        reason=say(
            "A low-interest loan through your bank, once these are done.",
            "Ein zinsgünstiges Darlehen über Ihre Bank, sobald diese Punkte erledigt sind.",
        ),
        deadline=deadline,
        deadline_note=note,
        fixes=fixes,
        **programme,
    )
