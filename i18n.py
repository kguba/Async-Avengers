# ruff: noqa: E501  (sentences read and proofread better on one line each)
"""English and German. The English text is the key, so templates read as before and a string
missing from DE simply stays English (a test checks that none is missing)."""

from contextvars import ContextVar
from datetime import date

from markupsafe import Markup

LANGS = ("en", "de")

# Set per request by the middleware in app.py, so every template and macro can read it.
lang: ContextVar[str] = ContextVar("lang", default="en")

MONTHS_DE = [
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
]
MONTHS_SHORT_DE = [
    "Jan.",
    "Feb.",
    "März",
    "Apr.",
    "Mai",
    "Juni",
    "Juli",
    "Aug.",
    "Sept.",
    "Okt.",
    "Nov.",
    "Dez.",
]


def text(key: str, language: str = "", **values) -> str:
    """The text in the current language, with {placeholders} filled in."""
    language = language or lang.get()
    return (DE.get(key, key) if language == "de" else key).format(**values)


def t(key: str, **values) -> Markup:
    """For templates: the text is ours and trusted; values are escaped unless already Markup."""
    found = DE.get(key, key) if lang.get() == "de" else key
    return Markup(found).format(**values)


def day(d: date, language: str = "") -> str:
    """15 Jan 2027, or 15. Jan. 2027."""
    if (language or lang.get()) == "de":
        return f"{d.day}. {MONTHS_SHORT_DE[d.month - 1]} {d.year}"
    return f"{d.day} {d:%b %Y}"


def month(d: date, language: str = "") -> str:
    """March 2025, or März 2025."""
    if (language or lang.get()) == "de":
        return f"{MONTHS_DE[d.month - 1]} {d.year}"
    return f"{d:%B %Y}"


def money(amount: int, language: str = "") -> str:
    """€20,000, or 20.000 €."""
    if (language or lang.get()) == "de":
        return f"{amount:,} €".replace(",", ".")
    return f"€{amount:,}"


# What pydantic calls each field, as the form labels it.
FIELDS_DE = {
    "city": "Sitz",
    "legal_form": "Rechtsform",
    "first_registered": "Erste Anmeldung",
    "founders": "Gesellschafter",
    "share_percent": "Anteil",
    "role": "Rolle",
    "full_time": "Vollzeit",
    "product": "Was Sie verkaufen",
    "customers": "An wen",
    "in_use": "Funktioniert es, und wer nutzt es?",
    "own_technology": "Selbst entwickelte Technologie",
    "benefit": "Nutzen für Menschen oder Umwelt",
    "costs_12_months_eur": "Alle Kosten",
    "salaries_eur": "davon Gehälter",
    "cash_after_orders_eur": "Liquidität nach geplanten Ausgaben",
    "orders": "Bestellung",
    "description": "Bestellung oder Vertrag",
    "date": "Datum der Unterschrift",
    "signed": "Unterschrieben",
    "funding_approved": "Bereits bewilligte Förderungen",
}

ERRORS_DE = {
    "missing": "Diese Angabe fehlt.",
    "int_parsing": "Bitte geben Sie eine ganze Zahl ein.",
    "int_from_float": "Bitte geben Sie eine ganze Zahl ein.",
    "float_parsing": "Bitte geben Sie eine Zahl ein.",
    "less_than_equal": "Dieser Wert ist zu hoch.",
    "greater_than_equal": "Dieser Wert ist zu niedrig.",
    "literal_error": "Bitte wählen Sie eine der Optionen.",
    "date_parsing": "Bitte geben Sie ein gültiges Datum ein.",
    "date_from_datetime_parsing": "Bitte geben Sie ein gültiges Datum ein.",
    "negative": "Bitte geben Sie einen Betrag von 0 oder mehr ein.",
    "share_range": "Bitte geben Sie einen Anteil zwischen 0 und 100 ein.",
}


# Which of the six questions each answer belongs to, so a problem names it and the form opens there.
STEP_OF = {
    "city": 1, "legal_form": 1, "first_registered": 2, "founders": 3,
    "product": 4, "customers": 4, "in_use": 4, "own_technology": 4, "benefit": 4,
    "costs_12_months_eur": 5, "salaries_eur": 5, "cash_after_orders_eur": 5,
    "orders": 6, "funding_approved": 6,
}  # fmt: skip

FIELDS_EN = {
    "city": "Place",
    "legal_form": "Legal form",
    "first_registered": "Company registered on",
    "founders": "Founder",
    "share_percent": "share",
    "role": "role",
    "full_time": "full-time",
    "product": "What you sell",
    "customers": "To whom",
    "in_use": "Does it work, and who uses it?",
    "own_technology": "Technology you developed yourselves",
    "benefit": "Benefit for people or the environment",
    "costs_12_months_eur": "All costs you will really pay",
    "salaries_eur": "of which salaries",
    "cash_after_orders_eur": "Cash left after planned orders",
    "orders": "Order",
    "description": "Order or contract",
    "date": "Signing date",
    "signed": "Signed",
    "funding_approved": "Grants or loans already approved",
}

ERRORS_EN = {
    "missing": "Please fill this in.",
    "int_parsing": "Please enter a whole number, e.g. 20000.",
    "int_from_float": "Please enter a whole number, e.g. 20000.",
    "float_parsing": "Please enter a number.",
    "less_than_equal": "This value is too high.",
    "greater_than_equal": "This value is too low.",
    "literal_error": "Please pick one of the options.",
    "date_parsing": "Please enter a valid date.",
    "date_from_datetime_parsing": "Please enter a valid date.",
    "negative": "Please enter an amount of 0 or more.",
    "share_range": "Please enter a share between 0 and 100.",
}


def first_step(errors: list[dict]) -> int:
    """The first of the six questions with a problem, so the questionnaire opens there."""
    return min((STEP_OF.get(str(e["loc"][0]), 1) for e in errors), default=1)


def problems(errors: list[dict], language: str = "") -> list[str]:
    """One plain line per invalid answer: its question number, the field and what to do."""
    german = (language or lang.get()) == "de"
    fields, messages = (FIELDS_DE, ERRORS_DE) if german else (FIELDS_EN, ERRORS_EN)
    fallback = "Bitte prüfen Sie diese Angabe." if german else "Please check this answer."
    lines = []
    for e in errors:
        # The form has one order, so it needs no number.
        loc = e["loc"][2:] if e["loc"][0] == "orders" else e["loc"]
        where = [fields.get(p, str(p)) if isinstance(p, str) else str(p + 1) for p in loc]
        # An empty box arrives as "" and fails as "not a number"; it is simply not answered yet.
        kind = "missing" if e.get("input") == "" else e["type"]
        if loc[-1] == "share_percent" and kind in ("less_than_equal", "greater_than_equal"):
            kind = "share_range"
        step = STEP_OF.get(str(e["loc"][0]), 1)
        lines.append(f"{step}. {' '.join(where)}: {messages.get(kind, fallback)}")
    return lines


DE = {
    # Shared
    "Check these answers too": "Bitte prüfen Sie auch diese Angaben",
    "The verdicts below still use them as given.": "Die Ergebnisse unten verwenden sie trotzdem so, wie sie sind.",
    "2. The registration date is in the future.": "2. Das Datum der Anmeldung liegt in der Zukunft.",
    "3. The founders' shares add up to {total} %, not 100 %.": "3. Die Anteile der Gesellschafter ergeben zusammen {total} %, nicht 100 %.",
    "5. Salaries are higher than all costs; salaries are part of the costs.": "5. Die Gehälter sind höher als alle Kosten; Gehälter sind Teil der Kosten.",
    "6. The signing date has passed, but the order is not marked as signed.": "6. Das Datum der Unterschrift ist vorbei, aber die Bestellung ist nicht als unterschrieben markiert.",
    "Should we apply?": "Lohnt sich der Antrag?",
    "Back to top": "Nach oben",
    "Language": "Sprache",
    "Toggle dark mode": "Dunkelmodus umschalten",
    "Switch to dark mode": "Zum Dunkelmodus wechseln",
    "Switch to light mode": "Zum hellen Modus wechseln",
    "Try with Lena": "Mit Lena ausprobieren",
    "Check my company": "Mein Unternehmen prüfen",
    "How it works": "So funktioniert es",
    "Team": "Team",
    # Verdicts
    "Apply": "Beantragen",
    "Apply, but expect less": "Beantragen, aber mit weniger rechnen",
    "Fix first": "Erst nachbessern",
    "Ask first": "Erst nachfragen",
    "Skip": "Auslassen",
    "apply": "beantragen",
    "expect less": "weniger erwarten",
    "fix first": "erst nachbessern",
    "ask first": "erst nachfragen",
    "skip": "auslassen",
    # Landing
    "Main": "Hauptnavigation",
    "The gap": "Die Lücke",
    "See it decide": "Live-Beispiel",
    "One sentence can kill your grant.": "Ein einziger Satz kann Ihre Förderung kosten.",
    # Short enough to type out on one line on a phone: the reveal breaks if it wraps.
    "We find it first.": "Wir finden ihn.",
    "Vorab reads the fine print before you spend weeks on an application. Six questions, and it "
    "tells you: apply, fix something first, or walk away. With the rule behind every answer.": "Vorab liest das Kleingedruckte, bevor Sie Wochen in einen Antrag stecken. Sechs Fragen, "
    "und Sie wissen: beantragen, erst etwas nachbessern oder es lassen. Mit der Regel hinter "
    "jeder Antwort.",
    "For start-ups and small companies in Germany": "Für Start-ups und kleine Unternehmen in Deutschland",
    "A founder reading a funding programme's rules": "Eine Gründerin liest die Regeln eines Förderprogramms",
    "Late on a Thursday, Lena finds six grants. All six sound made for her.": "Donnerstag, spätabends: Lena findet sechs Förderprogramme. Alle sechs klingen, als wären "
    "sie für sie gemacht.",
    "Her software helps people keep their job while they care for a parent.": "Ihre Software hilft Menschen, ihren Job zu behalten, während sie einen Elternteil pflegen.",
    "She has €40,000 left and pays herself no salary.": "Sie hat noch 40.000 € und zahlt sich kein Gehalt aus.",
    "Two of the six are closed. One probably wants technology she doesn't have. And tomorrow she "
    "signs an order that could cost her a fourth. It's all written down somewhere. She just "
    "doesn't know which page.": "Zwei der sechs sind geschlossen. Eines verlangt vermutlich Technologie, die sie nicht "
    "hat. Und morgen unterschreibt sie eine Bestellung, die sie ein viertes kosten könnte. "
    "Irgendwo steht das alles. Sie weiß nur nicht, auf welcher Seite.",
    "Lena at her desk late in the evening": "Lena spätabends an ihrem Schreibtisch",
    "74%": "74 %",
    "of social enterprises surveyed in Berlin gave poor fit as a reason they had never used the "
    "city's funding. More than half didn't know the programmes.": "der befragten Sozialunternehmen in Berlin nannten fehlende Passung als Grund, warum sie "
    "die Förderung der Stadt nie genutzt haben. Mehr als die Hälfte kannte die Programme "
    "nicht.",
    "Berlin Senate study, 2026, section 3.4": "Studie des Berliner Senats, 2026, Abschnitt 3.4",
    "Plenty of tools say yes. What's missing is an honest no.": "Viele Tools sagen Ja. Was fehlt, ist ein ehrliches Nein.",
    "Which grants exist?": "Welche Förderungen gibt es?",
    "Databases answer that.": "Das beantworten Datenbanken.",
    "How do I write it?": "Wie schreibe ich den Antrag?",
    "AI tools help with that.": "Dabei helfen KI-Tools.",
    "Should I apply at all?": "Soll ich überhaupt einen Antrag stellen?",
    "That's Vorab.": "Das ist Vorab.",
    "Not every no is a no.": "Nicht jedes Nein ist ein Nein.",
    "Six questions about your company. Every programme gets one of five answers, each with the "
    "official rule behind it.": "Sechs Fragen zu Ihrem Unternehmen. Jedes Programm erhält eine von fünf Antworten, jeweils "
    "mit der offiziellen Regel dahinter.",
    "A rule rules you out. We show which one, and where to go instead.": "Eine Regel schließt Sie aus. Wir zeigen, welche, und wohin Sie sich stattdessen wenden "
    "können.",
    "The rules don't say clearly. We write the question to send.": "Die Regeln sind nicht eindeutig. Wir formulieren die Frage, die Sie stellen können.",
    "One thing stands in the way, and you can change it.": "Eine Sache steht im Weg, und Sie können sie ändern.",
    "You qualify, but for less than the headline amount.": "Sie sind förderfähig, erhalten aber weniger als den Höchstbetrag.",
    "You meet the rules we checked. A jury or bank still decides.": "Sie erfüllen die geprüften Regeln. Die Entscheidung trifft am Ende eine Jury oder Bank.",
    "Change Lena's mind. Watch the answer change.": "Ändern Sie Lenas Angaben. Sehen Sie zu, wie sich die Antwort ändert.",
    "These are Lena's real results, from the same rules the check uses. Flip one answer.": "Das sind Lenas echte Ergebnisse, nach denselben Regeln wie in der Prüfung. Ändern Sie "
    "eine Antwort.",
    "She signs the equipment order today": "Sie unterschreibt heute die Bestellung für die Ausstattung",
    "She traded as a GbR since October 2024": "Sie war schon ab Oktober 2024 als GbR tätig",
    "Open Lena's full check": "Lenas vollständige Prüfung öffnen",
    "Lena · six programmes": "Lena · sechs Programme",
    "Munich, GmbH, registered March 2025": "München, GmbH, angemeldet im März 2025",
    "Why you can believe the no": "Warum Sie dem Nein trauen können",
    "Fixed rules decide, Claude explains": "Feste Regeln entscheiden, Claude erklärt",
    "Each programme's rules are read once and saved. The verdict comes from those rules, never "
    "from a guess. Claude writes the explanation.": "Die Regeln jedes Programms werden einmal gelesen und gespeichert. Das Ergebnis folgt aus "
    "diesen Regeln, nie aus einer Vermutung. Claude schreibt die Erklärung.",
    "Every verdict shows its source": "Jedes Ergebnis nennt seine Quelle",
    "Each answer links to the official document and the rule it rests on, so you can check it "
    "yourself.": "Jede Antwort verlinkt das offizielle Dokument und die Regel, auf der sie beruht. So "
    "können Sie selbst nachprüfen.",
    "No made-up odds": "Keine erfundenen Chancen",
    "We don't score your chances. We say what the rules say, and that a jury or bank still "
    "decides.": "Wir bewerten nicht Ihre Erfolgsaussichten. Wir sagen, was in den Regeln steht, und dass "
    "am Ende eine Jury oder Bank entscheidet.",
    "Built in one day by team Async Avengers at the Claude Impact Lab in Munich, 10 December 2026.": "An einem Tag gebaut vom Team Async Avengers beim Claude Impact Lab in München, "
    "10. Dezember 2026.",
    "Story, rules and research": "Story, Regeln und Recherche",
    "Product and engineering": "Produkt und Entwicklung",
    "Data and engineering": "Daten und Entwicklung",
    "Market research": "Marktforschung",
    "Team Async Avengers at the Claude Impact Lab in Munich": "Team Async Avengers beim Claude Impact Lab in München",
    "Every grant tool tells you what exists. Ours tells you what's worth it.": "Jedes Förder-Tool zeigt Ihnen, was es gibt. Unseres sagt Ihnen, was sich lohnt.",
    "An honest answer for every funding programme, with the rule behind it.": "Eine ehrliche Antwort für jedes Förderprogramm, mit der Regel dahinter.",
    "Product": "Produkt",
    "Sources": "Quellen",
    "Project": "Projekt",
    "Women TechEU calls": "Women TechEU: Ausschreibungen",
    "City of Munich": "Landeshauptstadt München",
    "Federal Ministry for Economic Affairs": "Bundeswirtschaftsministerium",
    "GitHub repository": "GitHub-Repository",
    "MIT licence": "MIT-Lizenz",
    "Built in one day by Async Avengers · Munich, 10 Dec 2026": "An einem Tag gebaut von Async Avengers · München, 10. Dez. 2026",
    "Lena is invented. The rules are real, checked on 10 December 2026.": "Lena ist erfunden. Die Regeln sind echt, geprüft am 10. Dezember 2026.",
    "A prototype, not legal or funding advice. A jury or bank always decides.": "Ein Prototyp, keine Rechts- oder Fördermittelberatung. Die Entscheidung trifft immer "
    "eine Jury oder Bank.",
    # Start and questionnaire
    "Answer six questions about your company. For each funding programme you get a verdict, with "
    "the rule and source behind it.": "Beantworten Sie sechs Fragen zu Ihrem Unternehmen. Für jedes Förderprogramm erhalten Sie "
    "ein Ergebnis, mit der Regel und der Quelle dahinter.",
    "Lena is an invented founder with a Munich start-up.": "Lena ist eine erfundene Gründerin mit einem Münchner Start-up.",
    "Check these answers": "Bitte prüfen Sie diese Angaben",
    "Question {n} of {total}": "Frage {n} von {total}",
    "Back": "Zurück",
    "Next": "Weiter",
    "Show results": "Ergebnisse anzeigen",
    # The six questions
    "Place and legal form": "Sitz und Rechtsform",
    "First registration": "Erste Anmeldung",
    "Owners and full-time": "Gesellschafter und Arbeitszeit",
    "Product and technology": "Produkt und Technologie",
    "Costs and cash, next 12 months": "Kosten und Liquidität in den nächsten 12 Monaten",
    "Signed and funded": "Verträge und bewilligte Förderungen",
    "Pick a date": "Datum wählen",
    "Clear {label}": "Datum löschen: {label}",
    "Choose a date": "Datum auswählen",
    "State": "Bundesland",
    "Pick a state": "Bitte wählen",
    "Bavaria": "Bayern",
    "Hesse": "Hessen",
    "Lower Saxony": "Niedersachsen",
    "North Rhine-Westphalia": "Nordrhein-Westfalen",
    "Rhineland-Palatinate": "Rheinland-Pfalz",
    "Saxony": "Sachsen",
    "Saxony-Anhalt": "Sachsen-Anhalt",
    "Thuringia": "Thüringen",
    "Munich": "München",
    "Legal form": "Rechtsform",
    "not founded": "noch nicht gegründet",
    "Based in Munich": "Sitz in München",
    "Company registered on": "Angemeldet am",
    "Empty if not founded yet": "Leer lassen, falls noch nicht gegründet",
    "What you sell": "Was Sie verkaufen",
    "To whom": "An wen",
    "Does it work, and who uses it?": "Funktioniert es, und wer nutzt es?",
    "Technology you developed yourselves": "Selbst entwickelte Technologie",
    "Benefit for people or the environment": "Nutzen für Menschen oder Umwelt",
    "All costs you will really pay": "Alle Kosten, die Sie tatsächlich zahlen",
    "of which salaries": "davon Gehälter",
    "Cash left after planned orders": "Liquidität nach geplanten Ausgaben",
    "Order or contract": "Bestellung oder Vertrag",
    "None": "Keine",
    "Signing date": "Datum der Unterschrift",
    "Signed": "Unterschrieben",
    "Grants or loans already approved": "Bereits bewilligte Zuschüsse oder Darlehen",
    "None. One per line.": "Keine. Eine pro Zeile.",
    "Share": "Anteil",
    "Role": "Rolle",
    "Full-time": "Vollzeit",
    "Share in % of founder {n}": "Anteil von Gesellschafter {n} in %",
    "Role of founder {n}": "Rolle von Gesellschafter {n}",
    "Founder {n} works full-time": "Gesellschafter {n} arbeitet in Vollzeit",
    "Remove founder {n}": "Gesellschafter {n} entfernen",
    "Add founder": "Gesellschafter hinzufügen",
    # Results
    "Example data": "Beispieldaten",
    "Lena · Zweitschicht, Munich": "Lena · Zweitschicht, München",
    "Your company": "Ihr Unternehmen",
    "View": "Ansicht",
    "Results": "Ergebnisse",
    "Answers": "Antworten",
    "Claude connection": "Claude-Verbindung",
    "Lena's answers": "Lenas Antworten",
    "Your answers": "Ihre Antworten",
    "Open a line to change it.": "Öffnen Sie eine Zeile, um sie zu ändern.",
    "Checking": "Wird geprüft",
    "Load Lena": "Lena laden",
    "What if: traded as a GbR since October 2024": "Angenommen: schon ab Oktober 2024 als GbR tätig",
    "{n} programmes checked": "{n} Programme geprüft",
    "Skipped ({n})": "Ausgelassen ({n})",
    "Amount": "Betrag",
    "now": "derzeit",
    "Deadline": "Frist",
    "To do first": "Zuerst erledigen",
    "{done} of {total} done": "{done} von {total} erledigt",
    "Fixes done": "Erledigte Punkte",
    "Steps done": "Erledigte Schritte",
    "Why?": "Warum?",
    "Start demo": "Demo starten",
    "Ask them first": "Vorher nachfragen",
    "Calls page": "Ausschreibungsseite",
    "Copy": "Kopieren",
    "Copied": "Kopiert",
    "Question to ask": "Frage an das Programm",
    "Better option: {name}": "Bessere Option: {name}",
    "Source: {label}": "Quelle: {label}",
    "Next steps": "Nächste Schritte",
    "Send them the question": "Frage an das Programm senden",
    "Answer needed by {deadline}": "Antwort nötig bis {deadline}",
    "Deadline: {deadline}": "Frist: {deadline}",
    "Question": "Frage",
    "Open": "Öffnen",
    # The folded answer lines
    "Registered {month}": "Angemeldet im {month}",
    "Not founded yet": "Noch nicht gegründet",
    "No state yet": "Noch kein Bundesland",
    "1 founder": "1 Gesellschafter",
    "{n} founders": "{n} Gesellschafter",
    "all full-time": "alle in Vollzeit",
    "{n} full-time": "{n} in Vollzeit",
    "{amount} costs": "{amount} Kosten",
    "{amount} salaries": "{amount} Gehälter",
    "no salaries": "keine Gehälter",
    "no orders": "keine Bestellungen",
    "{description} order": "Bestellung „{description}“",
    "signed": "unterschrieben",
    "signing today": "Unterschrift heute",
    "signing tomorrow": "Unterschrift morgen",
    "signing on {day}": "Unterschrift am {day}",
    "1 funding approved": "1 Förderung bewilligt",
    "{n} funding approved": "{n} Förderungen bewilligt",
    # Status page
    "Status": "Status",
    "Back to the check": "Zurück zur Prüfung",
    "Sends one short request to check the API key in {file}.": "Sendet eine kurze Anfrage, um den API-Schlüssel in {file} zu prüfen.",
    "Check the Claude connection": "Claude-Verbindung prüfen",
    "Checking…": "Wird geprüft …",
    "No API key found. Copy .env.example to .env and set it.": "Kein API-Schlüssel gefunden. Kopieren Sie .env.example nach .env und tragen Sie ihn ein.",
    "The API key in .env was rejected.": "Der API-Schlüssel in .env wurde abgelehnt.",
    "Cannot reach the Claude API. Check the network.": "Die Claude-API ist nicht erreichbar. Bitte prüfen Sie die Netzwerkverbindung.",
    "Claude API error {code}: {message}": "Claude-API-Fehler {code}: {message}",
    "Connected to {model}: {reply}": "Verbunden mit {model}: {reply}",
    "Connected": "Verbunden",
    "Not connected": "Nicht verbunden",
    # Agents
    "Run the real agents": "Die echten Agenten ausführen",
    "On the answers above, step by step. These make paid Apify and Claude calls and can take a few minutes; keys come from {file}.": "Auf Basis der Antworten oben, Schritt für Schritt. Dabei entstehen kostenpflichtige Aufrufe bei Apify und Claude, und es kann einige Minuten dauern; die Schlüssel stammen aus {file}.",
    "Find programmes": "Programme finden",
    "Searches the Förderdatenbank, about 2,500 programmes, by region and your words.": "Durchsucht die Förderdatenbank mit rund 2.500 Programmen nach Region und Ihren Suchbegriffen.",
    "Search the Förderdatenbank": "Förderdatenbank durchsuchen",
    "Search words": "Suchbegriffe",
    "Deep research": "Gründliche Recherche",
    "Picks the programmes that fit best, reads their official rules, quotes each requirement and collects others' experiences. Saved for the next steps.": "Wählt die am besten passenden Programme, liest ihre offiziellen Regeln, zitiert jede Anforderung und sammelt Erfahrungen anderer. Wird für die nächsten Schritte gespeichert.",
    "Research the best matches": "Beste Treffer recherchieren",
    "How many programmes": "Wie viele Programme",
    "Knockout check": "Ausschlussprüfung",
    "Checks every saved programme rule by rule against your answers. Fixed rules decide, Claude explains.": "Prüft jedes gespeicherte Programm Regel für Regel anhand Ihrer Antworten. Feste Regeln entscheiden, Claude erklärt.",
    "Run the knockout check": "Ausschlussprüfung starten",
    "Worth applying? Combine grants": "Lohnt sich der Antrag? Förderungen kombinieren",
    "Amount × your chance of approval − hours × hourly cost, as a range. You enter the chance: the AI never guesses it. Then which programmes run together, block each other or open the next.": "Betrag × Ihre Bewilligungschance − Stunden × Stundensatz, als Spanne. Die Chance geben Sie ein: Die KI schätzt sie nie. Danach: welche Programme sich kombinieren lassen, sich gegenseitig ausschließen oder den Weg zum nächsten eröffnen.",
    "Decide": "Entscheiden",
    "Hours for the application": "Stunden für den Antrag",
    "Hourly cost in €": "Stundensatz in €",
    "Chance of approval, low (%)": "Bewilligungschance, niedrig (%)",
    "Chance of approval, high (%)": "Bewilligungschance, hoch (%)",
    # Questions dialog
    "Six questions. Every verdict comes with the rule behind it.": "Sechs Fragen. Zu jedem Ergebnis zeigen wir die Regel dahinter.",
    "Loading the questions": "Die Fragen werden geladen",
    "Close": "Schließen",
    "Apply: rules met and worth the time": "Beantragen: Regeln erfüllt und die Zeit wert",
    "Fix this to get this": "Erst das beheben, dann gibt es das",
    "Not worth it": "Lohnt sich nicht",
    "Worth {low} to {high}: {amount} × your chance of approval, minus {cost} of your time.": "Wert {low} bis {high}: {amount} × Ihre Bewilligungschance, minus {cost} für Ihre Zeit.",
    "Even at your highest chance it costs more than it brings.": "Selbst bei Ihrer höchsten Chance kostet es mehr, als es bringt.",
    "No euro amount to work with: a loan, or no sum in the rules.": "Kein Eurobetrag zum Rechnen: ein Kredit, oder die Regeln nennen keine Summe.",
    "Fixing this also opens: {names}": "Wenn Sie das beheben, öffnet sich auch: {names}",
    "Drafting the application is the next step, not built yet": "Den Antrag entwerfen ist der nächste Schritt, noch nicht gebaut",
    "Prepare application": "Antrag vorbereiten",
    "Check with the real engine": "Mit der echten Prüfung checken",
    "Every saved programme, rule by rule, against your answers. Fixed rules decide, Claude explains. This takes about a minute and makes paid Claude calls.": "Jedes gespeicherte Programm, Regel für Regel, gegen Ihre Antworten. Feste Regeln entscheiden, Claude erklärt. Das dauert etwa eine Minute und kostet Claude-Aufrufe.",
    "Run the check": "Prüfung starten",
    "You meet the rules we checked.": "Sie erfüllen die geprüften Regeln.",
    "Closed": "Geschlossen",
    "No date in the rules": "Kein Datum in den Regeln",
    "Answers for the form ({n})": "Antworten für das Formular ({n})",
    "Application": "Antrag",
    "Based on: {source}": "Grundlage: {source}",
    "Checklist before sending ({n})": "Checkliste vor dem Absenden ({n})",
    "Earlier funding, with amounts and dates": "Frühere Förderungen, mit Beträgen und Daten",
    "Fill the online form for you": "Das Online-Formular für Sie ausfüllen",
    "Fill the open page": "Offene Seite ausfüllen",
    "Filled {n} fields, marked in orange. Nothing was sent: check each one in the browser.": "{n} Felder ausgefüllt, orange markiert. Nichts wurde gesendet: Prüfen Sie jedes Feld im Browser.",
    "For example: We want to build a second product for care homes and need about €60,000 for two developers in 2027. One founder did research at TU Munich. We received €8,000 from EXIST in 2024. ...": "Zum Beispiel: Wir wollen ein zweites Produkt für Pflegeheime bauen und brauchen 2027 etwa 60.000 € für zwei Entwickler. Eine Gründerin hat an der TU München geforscht. 2024 haben wir 8.000 € von EXIST bekommen. ...",
    "Helpful to mention:": "Hilfreich zu erwähnen:",
    "Link to the online form": "Link zum Online-Formular",
    "Look first, for a few cents": "Erst schauen, für ein paar Cent",
    "Open in the browser": "Im Browser öffnen",
    "Opens a browser window on the computer this app runs on. Log in there if the portal asks and go to the form, then press Fill. It never sends anything: you check every field and send it yourself.": "Öffnet ein Browserfenster auf dem Computer, auf dem diese App läuft. Melden Sie sich dort an, wenn das Portal danach fragt, gehen Sie zum Formular und drücken Sie dann Ausfüllen. Es sendet nie etwas: Sie prüfen jedes Feld und senden selbst.",
    "Outline ({n} sections)": "Gliederung ({n} Abschnitte)",
    "step {n}": "Schritt {n}",
    "To the programme": "Zur Förderung",
    "{n} programmes found": "{n} Programme gefunden",
    "best fit first": "am besten passende zuerst",
    "Other matches ({n})": "Weitere Treffer ({n})",
    "open until {day}": "offen bis {day}",
    "Quoted rules": "Zitierte Regeln",
    "Facts": "Fakten",
    "Experiences": "Erfahrungen",
    "{n} quotes left out as unverified": "{n} Zitate als unbestätigt weggelassen",
    "Nothing saved.": "Nichts gespeichert.",
    "What ran ({n} steps)": "Was gelaufen ist ({n} Schritte)",
    "{a} answers · {s} sections · {c} to do · {m} missing": "{a} Antworten · {s} Abschnitte · {c} zu erledigen · {m} fehlen",
    "Partners and research institutions": "Partner und Forschungseinrichtungen",
    "Planned investments and costs": "Geplante Investitionen und Kosten",
    "Programmes": "Programme",
    "Save and run the check": "Speichern und Prüfung starten",
    "Stays on this computer; it goes only to Claude for the checks.": "Bleibt auf diesem Computer; es geht nur für die Prüfungen an Claude.",
    "Steps": "Schritte",
    "Still missing: add it to your context and draft again": "Fehlt noch: im Kontext ergänzen und neu entwerfen",
    "Team and planned hires": "Team und geplante Einstellungen",
    "Tell us more": "Mehr erzählen",
    "Then research the best matches, a few minutes": "Dann die besten Treffer recherchieren, ein paar Minuten",
    "Timeline": "Zeitplan",
    "Verdicts": "Ergebnisse",
    "What is new about your product": "Was an Ihrem Produkt neu ist",
    "What the money is for": "Wofür das Geld ist",
    "Who founded it": "Wer gegründet hat",
    "Worth it?": "Lohnt es sich?",
    "Your draft": "Ihr Entwurf",
    "Tell us more about your company": "Erzählen Sie mehr über Ihr Unternehmen",
    "The six answers are the basics. Everything else you write here is read by the research, the check and the application draft, so the programmes fit better and the draft has less to fill in later.": "Die sechs Antworten sind die Grundlage. Alles, was Sie hier schreiben, lesen die Recherche, die Prüfung und der Antragsentwurf mit. So passen die Programme besser, und im Entwurf bleibt später weniger offen.",
    "Find programmes for you": "Programme für Sie finden",
    "Searches the Förderdatenbank, about 2,500 programmes, then reads the official rules of the best matches, with a quote for every requirement. New programmes join the check below.": "Durchsucht die Förderdatenbank mit rund 2.500 Programmen und liest dann die offiziellen Regeln der besten Treffer, mit einem Zitat für jede Voraussetzung. Neue Programme kommen in die Prüfung unten.",
    "How many programmes to research": "Wie viele Programme recherchieren",
    "Your verdicts": "Ihre Ergebnisse",
    "Every saved programme, rule by rule, against your answers and context. Fixed rules decide, Claude explains, and each card quotes the rule behind it.": "Jedes gespeicherte Programm, Regel für Regel, gegen Ihre Antworten und Ihren Kontext. Feste Regeln entscheiden, Claude erklärt, und jede Karte zitiert die Regel dahinter.",
    "Worth applying? Which ones combine?": "Lohnt sich der Antrag? Was lässt sich kombinieren?",
    "Amount × your chance of approval, minus hours × hourly cost, as a range. You enter the chance: the AI never guesses it. Then which programmes run together, block each other or open the next. The result appears on each card.": "Betrag × Ihre Bewilligungschance, minus Stunden × Stundensatz, als Spanne. Die Chance geben Sie ein: die KI schätzt sie nie. Dann, welche Programme zusammen laufen, sich ausschließen oder das nächste öffnen. Das Ergebnis steht auf jeder Karte.",
    "Prepare the application": "Den Antrag vorbereiten",
    "On every card that says Apply, press Prepare application. It drafts the outline, the answers for the form and a checklist from your answers and context, and lists what is still missing instead of guessing. Then it can open the online form in a browser and fill the fields for you. It never sends anything: you check it and send it yourself.": "Drücken Sie auf jeder Karte mit „Beantragen“ auf „Antrag vorbereiten“. Daraus entstehen aus Ihren Antworten und Ihrem Kontext eine Gliederung, Antworten für das Formular und eine Checkliste, und was noch fehlt, wird aufgelistet statt geraten. Dann kann es das Online-Formular im Browser öffnen und die Felder für Sie ausfüllen. Es sendet nie etwas: Sie prüfen und senden selbst.",
}
