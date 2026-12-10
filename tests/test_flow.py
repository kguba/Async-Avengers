import re

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)

LENA_FORM = {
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
    "own_technology": "Built on existing AI",
    "benefit": "Carers keep their jobs",
    "costs_12_months_eur": "20000",
    "salaries_eur": "0",
    "cash_after_orders_eur": "20000",
    "order_description": "€20,000 equipment",
    "order_date": "2026-12-11",
}


def verdicts(html):
    return re.findall(r'data-verdict="(\w+)"', html)


def test_start_offers_lena_and_your_own_company():
    html = client.get("/check").text

    assert 'href="/check?example=lena"' in html and "See an example" in html
    assert 'href="/check/questions"' in html and "Check my company" in html
    assert "data-verdict" not in html


def test_lena_path_lands_on_six_verdicts():
    html = client.get("/check?example=lena").text

    assert verdicts(html) == ["apply", "apply_less", "fix_first", "ask_first", "skip", "skip"]
    assert "Lena's answers" in html and "Example data" in html


def test_questionnaire_walks_six_steps_then_shows_results():
    html = client.get("/check/questions").text

    steps = re.findall(r'<fieldset id="step-(\d)"', html)
    assert steps == ["1", "2", "3", "4", "5", "6"]
    for n in range(1, 6):
        assert f'href="#step-{n + 1}"' in html
        assert f"Question {n} of 6" in html
    assert 'action="/check/results"' in html and "Show results" in html
    # The fields start empty, apart from one full-time founder.
    assert '<option value="" selected>Pick a state</option>' in html
    assert 'name="founders-0-share"' in html and 'name="founders-1-share"' not in html


def test_questionnaire_answers_start_the_real_check():
    html = client.post("/check/results", data=LENA_FORM).text

    # Your own company goes to the real engine; it waits for the context, so nothing runs yet.
    assert verdicts(html) == []
    assert 'hx-post="/agents/knockout"' in html and 'hx-trigger="load, click"' not in html
    assert 'name="real"' in html
    assert "Your answers" in html and "Example data" not in html


def test_missing_answers_return_to_the_questions_as_typed():
    html = client.post("/check/results", data={"state": "Berlin"}).text

    assert "Check these answers" in html
    assert '<option value="Berlin" selected>Berlin</option>' in html
    assert 'name="in_munich" >' in html


def test_questionnaire_adds_a_founder_without_checking():
    html = client.post("/check/founders", data={"founders_action": "add"}).text

    assert 'name="founders-1-share"' in html
    assert 'hx-post="/check/founders"' in html


def next_steps(html):
    return html[html.index('id="next-steps"') :]


def test_next_steps_list_kfws_two_fixes_question_and_apply_links():
    steps = next_steps(client.get("/check?example=lena").text)

    assert 'value="kfw-bank"' in steps and 'value="kfw-liable"' in steps
    assert "Women TechEU: Send them the question" in steps
    assert "Sage Impact: Apply" in steps and "Deadline: 15 Jan 2027" in steps
    assert "0 of 5 done" in steps


def test_ticking_both_kfw_fixes_turns_kfw_to_apply():
    data = {**LENA_FORM, "done": ["kfw-bank", "kfw-liable"]}

    html = client.post("/check", data=data).text

    kfw = html[html.index('id="card-kfw-startgeld"') :]
    assert kfw.index('data-verdict="apply"') < kfw.index("</article>")
    assert "2 of 6 done" in next_steps(html)
    assert "KfW StartGeld" in re.findall(
        r'data-row="apply"[^>]*>.*?</svg>\s*([^<]+?)\s*</a>', html, re.S
    )
    assert 'data-row="fix_first"' not in html


def test_check_my_company_opens_the_questions_in_a_dialog():
    html = client.get("/").text

    assert 'id="questions-dialog"' in html and 'class="dialog"' in html
    assert 'hx-get="/check/questions?fragment=1"' in html
    # Without JavaScript the button is still a link to the full questionnaire.
    assert html.count('href="/check/questions" onclick="event.preventDefault()') == 2


def test_questions_fragment_has_no_page_shell():
    html = client.get("/check/questions?fragment=1").text

    assert "<html" not in html and 'aria-label="Main"' not in html
    assert '<form id="questions"' in html and "Question 6 of 6" in html
    # The first Back closes the dialog instead of leaving the page.
    assert "this.closest('dialog').close()" in html and 'href="/check"' not in html


def test_questions_and_results_pages_show_the_nav():
    pages = [
        client.get("/check/questions").text,
        client.get("/check?example=lena").text,
        client.post("/check/results", data=LENA_FORM).text,
    ]
    for html in pages:
        assert '<nav class="mx-auto' in html and 'aria-label="Main"' in html
        assert 'href="/#decide"' in html


def test_questionnaire_keeps_answers_in_this_tab_and_reopens_on_its_step():
    questions = client.get("/check/questions").text
    start = client.get("/check").text

    assert '"vorab-questions"' in questions and "sessionStorage.setItem" in questions
    assert "showModal()" in start and "#step-" in start


def test_kfw_fix_bar_fills_with_each_tick_and_the_reasons_stay_folded():
    def kfw_card(done):
        html = client.post("/check", data={**LENA_FORM, "done": done}).text
        kfw = html[html.index('id="card-kfw-startgeld"') :]
        return kfw[: kfw.index("</article>")]

    for done, verdict, width in [
        ([], "fix_first", 0.0),
        (["kfw-bank"], "fix_first", 50.0),
        (["kfw-bank", "kfw-liable"], "apply", 100.0),
    ]:
        card = kfw_card(done)
        assert f'data-tone="{verdict}" aria-label="Fixes done"' in card
        assert f'id="progress-kfw-startgeld" style="width: {width}%"' in card
        # The fixes themselves sit in the closed "Why?" section.
        why = card[card.index("<details") :]
        assert "<details " in card and " open" not in why[: why.index(">")]
        assert "All 3 owners agree to be liable." in why
