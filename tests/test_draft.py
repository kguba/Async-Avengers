import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_agents import FORM, run

import agents
from app import app
from pipeline import autofill, draft
from pipeline.autofill import Value, Values
from pipeline.draft import Draft, FormAnswer, Section
from pipeline.models import Rule
from pipeline.research import Research

client = TestClient(app)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(agents, "_client", lambda: None)


DRAFT = Draft(
    language="de",
    outline=[Section(title="Vorhaben", text="Wir bauen ein Produkt für Pflegeheime.")],
    form_answers=[
        FormAnswer(question="Was ist neu?", answer="Pflege-Schichtplanung.", based_on="context")
    ],
    checklist=["De-minimis-Erklärung"],
    missing=["Geplante Einstellungen 2027"],
)


def research() -> Research:
    rule = Rule(
        id="start-1",
        programme_id="start",
        requirement="Founded at most two years ago",
        quote="Gründung maximal zwei Jahre",
        place="Nr. 3",
        question=2,
    )
    return Research(
        programme_id="start",
        source_url="https://example.org/start",
        why_picked="",
        name="Start",
        kind="grant",
        amount="bis zu 36.000 Euro",
        open_until=date(2027, 6, 30),
        rules=[rule],
        facts=[],
        not_stated=[],
        experiences=[],
        unverified=[],
        fetched=[],
    )


class FakeClient:
    def __init__(self, output):
        self.output = output
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **request):
        self.request = request
        return SimpleNamespace(stop_reason="end_turn", stop_details=None, parsed_output=self.output)


def test_draft_reads_rules_and_the_founders_context(lena):
    lena.context = "We plan two hires in 2027."
    fake = FakeClient(DRAFT)
    assert draft.draft_application(fake, lena, research()) == DRAFT
    content = fake.request["messages"][0]["content"]
    assert "Gründung maximal zwei Jahre" in content and "We plan two hires in 2027." in content


def test_context_from_the_page_reaches_the_answers():
    from app import parse_form

    assert (
        parse_form({**FORM, "context": "  Two hires in 2027. "}).answers.context
        == "Two hires in 2027."
    )


def test_company_page_has_the_context_field_and_the_five_steps():
    html = client.post("/check/results", data={**FORM, "state": "Bavaria"}).text
    assert '<textarea form="answers" name="context"' in html
    for anchor in ("flow-context", "flow-programmes", "flow-check", "flow-worth", "flow-draft"):
        assert f'id="{anchor}"' in html
    assert "What if: traded as a GbR" not in html  # Lena's stage twist only


def test_lena_keeps_her_page():
    html = client.get("/check?example=lena").text
    assert 'name="context"' not in html and "What if: traded as a GbR" in html


def test_draft_route_shows_the_draft_and_the_fill_controls(monkeypatch):
    monkeypatch.setattr(agents.knockout, "load_programme", lambda pid: ([], research()))
    monkeypatch.setattr(agents.draft, "draft_application", lambda *a: DRAFT)
    page = run("draft", programme_id="start")
    assert "Geplante Einstellungen 2027" in page and "Pflege-Schichtplanung." in page
    assert 'value="https://example.org/start"' in page and 'hx-post="/agents/browser/fill"' in page


def test_fill_route_lists_what_it_filled(monkeypatch):
    monkeypatch.setattr(agents.knockout, "load_programme", lambda pid: ([], research()))
    monkeypatch.setattr(agents.draft, "draft_application", lambda *a: DRAFT)
    drafted = run("draft", programme_id="start")
    job = drafted.split('"draft_job": "')[1].split('"')[0]
    monkeypatch.setattr(agents.autofill, "fill_page", lambda *a: [("Was ist neu?", "Pflege")])
    page = run("browser/fill", draft_job=job)
    assert "Filled 1 fields" in page and "Was ist neu?" in page


def test_fill_needs_a_link():
    assert "starting with https://" in run("browser/open", url="portal")


CHROMIUM = "/opt/pw-browsers/chromium"

FORM_PAGE = """<form onsubmit="document.title = 'SENT'; return false">
  <label for="new">Was ist neu?</label><textarea id="new"></textarea>
  <label for="kind">Rechtsform</label>
  <select id="kind"><option>GmbH</option><option>UG</option></select>
  <label for="iban">IBAN</label><input id="iban">
  <input type="password" aria-label="Passwort">
  <button type="submit">Absenden</button>
</form>"""


@pytest.mark.skipif(not Path(CHROMIUM).exists(), reason="needs a local Chromium")
def test_fill_page_fills_matched_fields_and_never_submits(tmp_path, monkeypatch, lena):
    monkeypatch.setenv("CHROMIUM_PATH", os.path.realpath(CHROMIUM))
    monkeypatch.setattr(autofill, "PROFILE", tmp_path / "profile")
    page = tmp_path / "form.html"
    page.write_text(FORM_PAGE)
    # f0 textarea, f1 select, f2 IBAN; the password field is never listed.
    fake = FakeClient(
        Values(
            values=[
                Value(field_id="f0", value="Pflege-Schichtplanung."),
                Value(field_id="f1", value="AG"),  # not one of the options: dropped
                Value(field_id="f9", value="x"),  # no such field: dropped
            ]
        )
    )
    try:
        autofill.open_page(page.as_uri(), headless=True)
        filled = autofill.fill_page(fake, DRAFT, lena)
        listing = fake.request["messages"][0]["content"]
        browser_page = autofill._browser["context"].pages[-1]
        values = autofill._worker.submit(
            lambda: (
                browser_page.input_value("#new"),
                browser_page.input_value("#kind"),
                browser_page.title(),
            )
        ).result()
    finally:
        autofill.close()
    assert filled == [("Was ist neu?", "Pflege-Schichtplanung.")]
    assert "Passwort" not in listing and "f2 [text] IBAN" in listing
    assert values == ("Pflege-Schichtplanung.", "GmbH", "")  # nothing was submitted
