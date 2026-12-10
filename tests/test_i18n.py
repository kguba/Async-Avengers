import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import i18n
from app import LANG_COOKIE, app


def test_switching_sets_the_cookie_and_the_page_language():
    response = TestClient(app).get("/?lang=de")

    assert response.cookies.get(LANG_COOKIE) == "de"
    assert '<html lang="de">' in response.text


def test_the_cookie_lasts_only_this_browser_session():
    header = TestClient(app).get("/?lang=de").headers["set-cookie"].lower()

    assert "max-age" not in header
    assert "expires" not in header


def test_the_cookie_keeps_german_without_the_query():
    german = TestClient(app, cookies={LANG_COOKIE: "de"})

    assert '<html lang="de">' in german.get("/check").text


def test_english_is_the_default_and_unknown_languages_are_ignored():
    assert '<html lang="en">' in TestClient(app).get("/").text
    response = TestClient(app).get("/?lang=fr")
    assert '<html lang="en">' in response.text
    assert LANG_COOKIE not in response.cookies


@pytest.mark.parametrize("url", ["/", "/check?example=lena", "/check/questions", "/scorecard"])
def test_a_first_visit_is_english_everywhere(url):
    assert '<html lang="en">' in TestClient(app).get(url).text


def test_an_old_year_long_lang_cookie_no_longer_makes_pages_german():
    assert '<html lang="en">' in TestClient(app, cookies={"lang": "de"}).get("/").text


def test_choosing_german_sticks_until_english_is_chosen():
    client = TestClient(app)
    client.get("/?lang=de")
    assert '<html lang="de">' in client.get("/check?example=lena").text

    client.get("/check?lang=en")
    assert '<html lang="en">' in client.get("/").text


@pytest.mark.parametrize(
    "url, german, english",
    [
        ("/?lang=de", "Ein einziger Satz kann Ihre Förderung kosten.", "One sentence can kill"),
        ("/?lang=de", "Mit Lena ausprobieren", "Try with Lena"),
        ("/?lang=de", "Lohnt sich der Antrag?", "Should we apply?"),
        ("/check?example=lena&lang=de", "Lenas Antworten", "Lena's answers"),
        ("/check?example=lena&lang=de", "Erst nachbessern", "Fix first"),
        ("/check?example=lena&lang=de", "Nächste Schritte", "Next steps"),
        ("/check?example=lena&lang=de", "10.000 €", "€10,000"),
        ("/check?example=lena&lang=de", "15. Jan. 2027", "15 Jan 2027"),
        ("/check?example=lena&lang=de", "Unterschrift morgen", "signing tomorrow"),
        ("/check/questions?lang=de", "Frage 1 von 6", "Question 1 of 6"),
    ],
)
def test_german_pages_show_german_and_no_english(url, german, english):
    html = TestClient(app).get(url).text

    assert german in html
    assert english not in html


def test_english_still_renders_as_before():
    html = TestClient(app).get("/check?example=lena&lang=en").text

    assert '<html lang="en">' in html
    assert "Lena's answers" in html
    assert "€10,000" in html
    assert "Lenas Antworten" not in html


def test_the_switch_keeps_the_page_and_its_query():
    html = TestClient(app).get("/check?example=lena&lang=de").text

    assert 'href="/check?example=lena&amp;lang=en"' in html


def test_the_state_list_shows_german_names_but_posts_the_english_value():
    html = TestClient(app).get("/check?example=lena&lang=de").text

    assert '<option value="Bavaria" selected>Bayern</option>' in html


def test_invalid_answers_are_explained_in_german():
    german = TestClient(app, cookies={LANG_COOKIE: "de"})
    html = german.post("/check/results", data={"state": "Berlin"}).text

    assert "Bitte prüfen Sie diese Angaben" in html
    assert "Field required" not in html


def test_every_template_string_has_a_german_text():
    keys = {
        key
        for path in Path("templates").glob("*.html")
        for _, key in re.findall(r"""\bt\((["'])(.+?)\1""", path.read_text())
    }
    assert keys
    assert sorted(k for k in keys if k not in i18n.DE) == []
