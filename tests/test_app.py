from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import app, parse_form

client = TestClient(app)

VENDOR_FILES = [
    "/static/vendor/htmx.min.js",
    "/static/vendor/tailwindcss-browser.js",
    "/static/vendor/basecoat.cdn.min.css",
]


def test_index_uses_local_ui_files():
    response = client.get("/")

    assert response.status_code == 200
    assert "Should we apply?" in response.text
    for path in VENDOR_FILES:
        assert path in response.text


@pytest.mark.parametrize("path", VENDOR_FILES)
def test_ui_files_are_served_without_internet(path):
    assert client.get(path).status_code == 200


def test_connection_without_key_explains_the_fix(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    response = client.post("/connection")

    assert response.status_code == 200
    assert "No API key found" in response.text
    assert 'data-variant="destructive"' in response.text


def test_index_shows_six_programme_cards_with_lenas_verdicts():
    response = client.get("/")

    assert response.text.count('<article class="card') == 6
    assert "2 apply · 1 fix · 1 ask · 2 skip" in response.text
    for verdict in ["Apply", "Apply, but expect less", "Fix first", "Ask first", "Skip"]:
        assert f">{verdict}</span>" in response.text
    assert "About €10,000 now" in response.text
    assert (
        "<li>Apply at your bank before you sign the €20,000 equipment order.</li>" in response.text
    )
    assert "<li>All 3 owners agree to be liable.</li>" in response.text
    assert "No fixed date: apply before you sign, so by today" in response.text
    assert "Eligibility check by 22 December 2026 (our own calculation)" in response.text
    assert 'href="https://www.kfw.de/067"' in response.text


def lena_form(**changes):
    """Lena's answers as the browser posts them."""
    form = {
        "city": "Munich",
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
    response = client.get("/")

    assert 'name="city" class="input" value="Munich"' in response.text
    assert 'value="2025-03-01"' in response.text
    assert 'name="founders-2-role"' in response.text
    assert 'name="founders-3-role"' not in response.text
    assert 'name="traded_as_gbr" >' in response.text


def test_check_returns_lenas_verdicts():
    response = client.post("/check", data=lena_form())

    assert response.status_code == 200
    assert "2 apply · 1 fix · 1 ask · 2 skip" in response.text
    assert "<form" not in response.text


def test_gbr_twist_turns_start_zuschuss_into_skip():
    response = client.post("/check", data=lena_form(traded_as_gbr="on"))

    assert "1 apply · 1 fix · 1 ask · 3 skip" in response.text
    card = start_zuschuss_card(response.text)
    assert 'data-verdict="skip"' in card
    assert "on 1 October 2024" in card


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


def test_add_founder_rerenders_the_form_and_the_verdicts():
    response = client.post("/founders", data=lena_form(founders_action="add"))

    assert 'name="founders-3-role"' in response.text
    assert "All 4 owners agree to be liable." in response.text


def test_remove_founder_renumbers_the_rows():
    response = client.post("/founders", data=lena_form(founders_action="remove-0"))

    assert 'name="founders-2-role"' not in response.text
    assert (
        'name="founders-0-role" class="input min-w-24 flex-1" placeholder="Role"' in response.text
    )
    assert "All 2 owners agree to be liable." in response.text


def test_invalid_answer_is_explained_instead_of_failing():
    response = client.post("/check", data=lena_form(costs_12_months_eur=""))

    assert response.status_code == 200
    assert "Check these answers" in response.text
    assert "costs_12_months_eur" in response.text
