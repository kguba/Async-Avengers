import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import app, parse_form, place

client = TestClient(app)

VENDOR_FILES = [
    "/static/vendor/htmx.min.js",
    "/static/vendor/tailwindcss-browser.js",
    "/static/vendor/basecoat-nova.cdn.min.css",
]


def test_index_uses_local_ui_files():
    response = client.get("/check?example=lena")

    assert response.status_code == 200
    assert "Should we apply?" in response.text
    for path in VENDOR_FILES:
        assert path in response.text


@pytest.mark.parametrize("path", VENDOR_FILES)
def test_ui_files_are_served_without_internet(path):
    assert client.get(path).status_code == 200


def test_connection_check_lives_on_the_status_page():
    assert "/connection" not in client.get("/check?example=lena").text
    assert 'hx-post="/connection"' in client.get("/status").text


def test_connection_without_key_explains_the_fix(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    response = client.post("/connection")

    assert response.status_code == 200
    assert "No API key found" in response.text
    assert 'data-variant="destructive"' in response.text


def summary(html):
    """The counts in words, as a reader sees them."""
    start = html.index("data-summary>")
    words = re.sub(r"<[^>]+>", " ", html[start + 13 : html.index("</p>", start)])
    return " ".join(words.replace("·", " ").split())


def summary_rows(html):
    """The summary's chips by verdict: the programmes each verdict links to, best first."""
    rows: dict[str, list[str]] = {}
    for v, name in re.findall(r'data-row="(\w+)"[^>]*>.*?</svg>\s*([^<]+?)\s*</a>', html, re.S):
        rows.setdefault(v, []).append(name)
    return rows


def verdict_order(html):
    return re.findall(r'data-verdict="(\w+)"', html)


def test_index_lists_lenas_verdicts_best_first_with_skips_folded_away():
    html = client.get("/check?example=lena").text

    assert summary(html) == "1 apply 1 expect less 1 fix first 1 ask first 2 skip"
    assert summary_rows(html) == {
        "apply": ["Sage Impact"],
        "apply_less": ["Start?Zuschuss!"],
        "fix_first": ["KfW StartGeld"],
        "ask_first": ["Women TechEU"],
        "skip": ["Munich Impact Incubator", "Nachhaltig wirken"],
    }
    assert 'href="#card-start-zuschuss"' in html
    assert verdict_order(html) == [
        "apply",
        "apply_less",
        "fix_first",
        "ask_first",
        "skip",
        "skip",
    ]
    skipped = html[html.index("data-skipped") :]
    assert "Skipped (2)" in skipped
    assert "Munich Impact Incubator" in skipped and "Nachhaltig wirken" in skipped
    assert '<details class="group space-y-4" data-skipped>' in html
    # Lena's six results: one of each verdict and two skips.
    assert [v for v in verdict_order(html)].count("skip") == 2


def test_index_cards_show_amount_deadline_fixes_and_question():
    html = client.get("/check?example=lena").text

    # Numbers are plain text, so they show even where motion doesn't run.
    assert '<span style="view-transition-name: amount-start-zuschuss">€10,000</span>' in html
    assert "0 of 2 done" in html
    assert "Apply at your bank before you sign the €20,000 equipment order." in html
    assert "All 3 owners agree to be liable." in html
    assert ">Today</p>" in html
    assert "<code>Hello, we are a Munich start-up founded in March 2025" in html
    assert 'href="https://womentecheurope.eu/active-calls/"' in html
    assert "<p>You meet the rules we checked.</p>" in html
    assert "<p>A jury still decides.</p>" in html
    assert "Better option: Social-Startup-Hub Bayern" in html
    assert 'hx-boost="true"' in html and "Load Lena" in html
    assert "data-copy" in html
    assert "Eligibility check, by our own calculation." in html
    assert 'href="https://www.kfw.de/067"' in html


def test_index_folds_each_answer_into_one_line():
    html = client.get("/check?example=lena").text

    for line in [
        "Munich · GmbH",
        "Registered March 2025",
        "3 founders, all full-time",
        "Software, built on existing AI",
        "€20,000 costs, no salaries",
        "€20,000 equipment order, signing tomorrow",
    ]:
        assert f">{line}</span>" in html
    assert '<details name="question"' in html


def lena_form(**changes):
    """Lena's answers as the browser posts them."""
    form = {
        "state": "Bavaria",
        "in_munich": "on",
        "legal_form": "GmbH",
        "first_registered": "2025-03-01",
        "founders-0-share": "40",
        "founders-0-role": "CEO",
        "founders-0-full_time": "on",
        "founders-1-share": "30",
        "founders-1-role": "CTO",
        "founders-1-full_time": "on",
        "founders-2-share": "30",
        "founders-2-role": "COO",
        "founders-2-full_time": "on",
        "product": "Software that helps small companies keep employees who care for a parent",
        "customers": "Small companies",
        "in_use": "Works and is sold to four small companies",
        "own_technology": "None: built on existing AI",
        "benefit": "Carers keep their jobs",
        "costs_12_months_eur": "20000",
        "salaries_eur": "0",
        "cash_after_orders_eur": "20000",
        "order_description": "€20,000 equipment",
        "order_date": "2026-12-11",
        "funding_approved": "",
    }
    return form | changes


def start_zuschuss_card(html):
    start = html.index("Start?Zuschuss!</h2>")
    return html[html.rindex("<article", 0, start) : html.index("</article>", start)]


def test_index_form_is_prefilled_with_lena():
    response = client.get("/check?example=lena")

    assert '<option value="Bavaria" selected>Bavaria</option>' in response.text
    assert 'name="in_munich" checked>' in response.text
    assert 'value="2025-03-01"' in response.text
    # Dates use Basecoat's date picker; its hidden date input is what the form posts.
    date_input = 'name="first_registered" id="first_registered" value="2025-03-01" hidden>'
    assert f'<input type="date" {date_input}' in response.text
    assert response.text.count('class="date-picker field"') == 2
    assert 'name="founders-2-role"' in response.text
    assert 'name="founders-3-role"' not in response.text
    assert 'name="traded_as_gbr" >' in response.text
    assert "open" not in response.text.split('<details name="question"')[1].split(">")[0]


def test_check_returns_lenas_verdicts():
    response = client.post("/check", data=lena_form())

    assert response.status_code == 200
    assert summary(response.text) == "1 apply 1 expect less 1 fix first 1 ask first 2 skip"
    assert "<form" not in response.text
    # The phone summary bar and the folded answer lines sit outside the target.
    assert '<div id="summary-bar" hx-swap-oob="innerHTML">' in response.text
    assert 'id="line-1" class="block" hx-swap-oob="true">Munich · GmbH<' in response.text


def test_gbr_twist_turns_start_zuschuss_into_skip():
    response = client.post(
        "/check", data=lena_form(traded_as_gbr="on", **{"prev_start-zuschuss": "apply_less"})
    )

    assert summary(response.text) == "1 apply 1 fix first 1 ask first 3 skip"
    rows = summary_rows(response.text)
    assert "apply_less" not in rows
    assert "Start?Zuschuss!" in rows["skip"] and len(rows["skip"]) == 3
    card = start_zuschuss_card(response.text)
    assert 'data-verdict="skip"' in card
    assert "on 1 Oct 2024" in card
    assert "data-changed" in card  # highlighted once, because its verdict flipped
    assert response.text.count("data-changed") == 1
    assert "Better option: KfW StartGeld" in card
    assert response.text.index('id="card-start-zuschuss"') > response.text.index("data-skipped")


def test_founder_rows_parse():
    form = lena_form(**{"founders-1-full_time": ""})
    del form["founders-1-full_time"]

    founders = parse_form(form).answers.founders

    assert [(f.share_percent, f.role, f.full_time) for f in founders] == [
        (40, "CEO", True),
        (30, "CTO", False),
        (30, "COO", True),
    ]


def test_gbr_twist_keeps_the_typed_registration_date():
    state = parse_form(lena_form(traded_as_gbr="on"))

    assert state.registered == date(2025, 3, 1)
    assert state.answers.first_registered == date(2024, 10, 1)


def test_add_founder_returns_the_rows_and_refreshes_the_verdicts():
    response = client.post("/founders", data=lena_form(founders_action="add"))

    assert 'name="founders-3-role"' in response.text
    # Only the rows are swapped, so the open question stays open.
    assert "<details" not in response.text.split('hx-swap-oob="innerHTML:#verdicts"')[0]
    assert "All 4 owners agree to be liable." in response.text
    assert 'id="line-3" class="block" hx-swap-oob="true">4 founders, all full-time<' in (
        response.text
    )


def test_remove_founder_renumbers_the_rows():
    response = client.post("/founders", data=lena_form(founders_action="remove-0"))

    assert 'name="founders-2-role"' not in response.text
    assert 'name="founders-0-role" class="input" placeholder="Role"' in response.text
    assert "All 2 owners agree to be liable." in response.text


def test_invalid_answer_is_explained_instead_of_failing():
    response = client.post("/check", data=lena_form(costs_12_months_eur=""))

    assert response.status_code == 200
    assert "Check these answers" in response.text
    assert "5. All costs you will really pay: Please fill this in." in response.text
    assert "costs_12_months_eur" not in response.text.split("<script>")[0]  # the shown text


def test_landing_leads_to_lenas_check_and_an_empty_one():
    html = client.get("/").text

    assert "One sentence can kill your grant." in html
    assert '<span class="type" style="--chars: 17"><span>We find it first.</span></span>' in html
    assert 'href="/check?example=lena"' in html and 'href="/check/questions"' in html
    assert "Not every no is a no." in html
    assert "/connection" not in html


def test_check_page_still_loads_lena():
    assert 'name="in_munich" checked>' in client.get("/check?example=lena").text


def test_landing_shows_the_hero_image_and_hides_missing_ones():
    html = client.get("/").text

    assert '<img src="/static/img/hero.webp"' in html
    assert 'alt="Pages of fine print, one line lit up"' in html
    assert '<img src="/static/img/story.webp"' in html
    assert '<img src="/static/img/team.webp"' in html


def test_landing_example_runs_the_real_checker():
    html = client.get("/").text
    assert verdict_order(html[html.index('id="preview"') :]) == [
        "apply",
        "apply_less",
        "fix_first",
        "ask_first",
        "skip",
        "skip",
    ]

    signed = client.post("/preview", data={"order_signed": "on"}).text
    kfw = signed[signed.index("KfW StartGeld") :]
    assert "An order is signed" in kfw
    assert verdict_order(signed).count("skip") == 3

    gbr = client.post("/preview", data={"traded_as_gbr": "on"}).text
    start = gbr[gbr.index("Start?Zuschuss!") :]
    assert "is before 11 Jan 2025" in start


def test_place_is_munich_or_the_state():
    assert place({"state": "Bavaria", "in_munich": "on"}) == "Munich"
    assert place({"state": "Berlin"}) == "Elsewhere in Berlin"
    assert place({}) == ""

    form = lena_form(state="Berlin")
    del form["in_munich"]
    html = client.post("/check", data=form).text
    assert ">Berlin · GmbH<" in html


def test_load_lena_replaces_the_page_instead_of_nesting_it_in_the_verdicts():
    # The link is boosted and sits inside the form whose target is #verdicts.
    html = client.get("/check?example=lena").text
    link = re.search(r'<a href="/check\?example=lena" hx-boost="true"[^>]*>', html).group(0)

    assert 'hx-target="body"' in link


def test_questionnaire_opens_on_the_first_question_with_a_problem():
    form = lena_form(costs_12_months_eur="", salaries_eur="")
    html = client.post("/check/results", data=form).text

    assert '<fieldset id="step-5" class="space-y-3 px-6" data-open>' in html
    assert '<fieldset id="step-1" class="space-y-3 px-6" >' in html
    assert "5. of which salaries: Please fill this in." in html


def test_problems_are_in_german_when_german_is_chosen():
    form = lena_form(costs_12_months_eur="")
    html = client.post("/check/results?lang=de", data=form).text

    assert "5. Alle Kosten: Diese Angabe fehlt." in html


def test_every_page_offers_the_demo_and_loads_its_script():
    html = client.get("/check?example=lena&lang=en").text

    assert (
        'href="/check?example=lena&amp;demo=1"' in html
        or 'href="/check?example=lena&demo=1"' in html
    )
    assert "Start demo" in html
    assert '<script src="/static/demo.js" defer></script>' in html
    assert client.get("/static/demo.js").status_code == 200
