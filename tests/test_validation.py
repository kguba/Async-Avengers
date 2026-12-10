"""Every answer field on wrong or missing input: errors stop the check, warnings only show."""

from html import unescape

import pytest
from fastapi.testclient import TestClient

from app import LANG_COOKIE, app
from tests.test_flow import LENA_FORM

client = TestClient(app)
german = TestClient(app, cookies={LANG_COOKIE: "de"})


def lena(**changes):
    form = {**LENA_FORM, **changes}
    return {k: v for k, v in form.items() if v is not None}


def answers_panel(form, browser=client):
    response = browser.post("/check", data=form)
    assert response.status_code == 200
    return unescape(response.text)


ERRORS = [
    ({"state": "", "in_munich": None}, "1. Place: Please fill this in."),
    ({"legal_form": "AG"}, "1. Legal form: Please pick one of the options."),
    ({"legal_form": ""}, "1. Legal form: Please fill this in."),
    ({"first_registered": "2025-13-01"}, "2. Company registered on: Please enter a valid date."),
    ({"founders-0-share": ""}, "3. Founder 1 share: Please fill this in."),
    ({"founders-0-share": "forty"}, "3. Founder 1 share: Please enter a number."),
    ({"founders-0-share": "120"}, "3. Founder 1 share: Please enter a share between 0 and 100."),
    ({"founders-1-share": "-5"}, "3. Founder 2 share: Please enter a share between 0 and 100."),
    ({"founders-2-role": " "}, "3. Founder 3 role: Please fill this in."),
    ({"product": ""}, "4. What you sell: Please fill this in."),
    ({"customers": " "}, "4. To whom: Please fill this in."),
    ({"in_use": ""}, "4. Does it work, and who uses it?: Please fill this in."),
    ({"own_technology": ""}, "4. Technology you developed yourselves: Please fill this in."),
    ({"benefit": ""}, "4. Benefit for people or the environment: Please fill this in."),
    ({"costs_12_months_eur": ""}, "5. All costs you will really pay: Please fill this in."),
    (
        {"costs_12_months_eur": "lots"},
        "5. All costs you will really pay: Please enter a whole number, e.g. 20000.",
    ),
    (
        {"costs_12_months_eur": "-1"},
        "5. All costs you will really pay: Please enter an amount of 0 or more.",
    ),
    ({"salaries_eur": "-100"}, "5. of which salaries: Please enter an amount of 0 or more."),
    (
        {"cash_after_orders_eur": "-5"},
        "5. Cash left after planned orders: Please enter an amount of 0 or more.",
    ),
    ({"order_date": ""}, "6. Signing date: Please fill this in."),
    ({"order_date": "tomorrow"}, "6. Signing date: Please enter a valid date."),
    ({"order_description": ""}, "6. Order or contract: Please fill this in."),
]


@pytest.mark.parametrize("changes, message", ERRORS, ids=[m for _, m in ERRORS])
def test_each_error_blocks_the_check_with_a_plain_message(changes, message):
    html = answers_panel(lena(**changes))

    assert "Check these answers" in html
    assert message in html
    assert "data-verdict" not in html


def test_a_form_without_founders_is_an_error():
    form = {k: v for k, v in LENA_FORM.items() if not k.startswith("founders-")}

    assert "3. Founder: Please fill this in." in answers_panel(form)


def test_every_problem_is_listed_at_once():
    html = answers_panel(lena(**{"founders-0-share": "abc", "founders-1-role": ""}, product=""))

    assert "3. Founder 1 share: Please enter a number." in html
    assert "3. Founder 2 role: Please fill this in." in html
    assert "4. What you sell: Please fill this in." in html


def test_a_bad_registration_date_reopens_question_two_instead_of_crashing():
    response = client.post("/check/results", data=lena(first_registered="01.03.2025"))

    assert response.status_code == 200
    assert '<fieldset id="step-2" class="space-y-3 px-6" data-open>' in response.text
    assert "2. Company registered on: Please enter a valid date." in response.text


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"costs_12_months_eur": "-1"},
         "5. Alle Kosten: Bitte geben Sie einen Betrag von 0 oder mehr ein."),
        ({"founders-0-share": "150"},
         "3. Gesellschafter 1 Anteil: Bitte geben Sie einen Anteil zwischen 0 und 100 ein."),
        ({"product": ""}, "4. Was Sie verkaufen: Diese Angabe fehlt."),
    ],
)  # fmt: skip
def test_errors_are_in_german(changes, message):
    assert message in answers_panel(lena(**changes), german)


WARNINGS = [
    ({"first_registered": "2027-01-01"}, "2. The registration date is in the future."),
    ({"founders-0-share": "30"}, "3. The founders' shares add up to 90 %, not 100 %."),
    (
        {"salaries_eur": "30000"},
        "5. Salaries are higher than all costs; salaries are part of the costs.",
    ),
    (
        {"order_date": "2026-12-01"},
        "6. The signing date has passed, but the order is not marked as signed.",
    ),
]


@pytest.mark.parametrize("changes, message", WARNINGS, ids=[m for _, m in WARNINGS])
def test_each_warning_shows_and_the_verdicts_still_render(changes, message):
    html = answers_panel(lena(**changes))

    assert "data-warnings" in html and message in html
    assert "Check these answers" not in html.replace("Check these answers too", "")
    assert html.count('data-verdict="') == 6


def test_a_signed_order_in_the_past_is_no_warning():
    assert "data-warnings" not in answers_panel(lena(order_date="2026-12-01", order_signed="on"))


def test_warnings_are_in_german():
    html = answers_panel(lena(salaries_eur="30000"), german)

    assert "5. Die Gehälter sind höher als alle Kosten; Gehälter sind Teil der Kosten." in html


def test_questionnaire_results_show_the_warning_above_the_real_check():
    html = unescape(client.post("/check/results", data=lena(**{"founders-0-share": "50"})).text)

    assert "3. The founders' shares add up to 110 %, not 100 %." in html
    assert html.index("data-warnings") < html.index('hx-post="/agents/knockout"')


def test_lenas_answers_have_no_error_or_warning():
    for html in (client.get("/check?example=lena").text, answers_panel(LENA_FORM)):
        assert "Check these answers" not in html
        assert "data-warnings" not in html


def test_the_browser_never_blocks_a_check_on_its_own():
    # Its min/max checks would stop the request silently; the server's messages say what to fix.
    assert '<form id="answers" class="card gap-4 overflow-visible" novalidate' in (
        client.get("/check?example=lena").text
    )
    assert 'id="questions" class="questionnaire card overflow-visible" novalidate' in (
        client.get("/check/questions").text
    )


def test_the_questionnaire_marks_the_fields_with_a_problem():
    form = lena(**{"founders-1-share": "120"}, product="", first_registered="1.3.2025", state="")
    del form["in_munich"]
    html = client.post("/check/results", data=form).text

    assert '<select id="state" name="state" class="select w-full" aria-invalid=true>' in html
    assert 'id="first_registered-text" aria-invalid=true' in html
    assert (
        'name="founders-1-share" type="number" min="0" max="100" step="any" aria-invalid=true'
        in html
    )
    assert 'name="product" class="input" value="" aria-invalid=true>' in html
    assert html.count("aria-invalid=true") == 4


def test_the_answers_panel_is_told_which_fields_to_mark():
    html = answers_panel(lena(order_date="", **{"founders-2-role": ""}))

    assert '["founders-2-role", "order_date"]' in html
    assert "removeAttribute('aria-invalid')" in client.get("/check?example=lena").text
