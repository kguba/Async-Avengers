import json
import re

from fastapi.testclient import TestClient

import app as app_module
from app import app

client = TestClient(app)


def saved_card(tmp_path, monkeypatch, ours_label: str):
    """The saved run with our side's label set, so the page is tested apart from any one run."""
    card = json.loads(app_module.SCORECARD_PATH.read_text())
    card["systems"]["ours"]["label"] = ours_label
    path = tmp_path / "scorecard.json"
    path.write_text(json.dumps(card))
    monkeypatch.setattr(app_module, "SCORECARD_PATH", path)
    return card


def test_scorecard_page_shows_each_system_out_of_the_total(tmp_path, monkeypatch):
    card = saved_card(tmp_path, monkeypatch, "Our agent")
    ours, chatbot = card["systems"]["ours"], card["systems"]["baseline"]
    response = client.get("/scorecard")

    text = visible_text(response.text)

    assert response.status_code == 200
    assert "Plain chatbot, one prompt" in text
    assert f"{chatbot['right_min']}–{chatbot['right_max']} of {card['total']}" in text
    assert f"{ours['right_min']} of {card['total']}" in text
    assert "Start?Zuschuss!" in text


def visible_text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_scorecard_leads_with_dead_ends_and_scores_each_verdict(tmp_path, monkeypatch):
    saved_card(tmp_path, monkeypatch, "Our agent: knockout on researched rules")
    html = client.get("/scorecard").text
    text = visible_text(html)

    # The saved run: our agent caught all 5 dead ends, the chatbot 1 to 2.
    assert "Dead ends caught 5 of 5" in text and "plain chatbot: 1–2 of 5" in text
    assert "Vorab 2 of 4 Chatbot 0 of 4" in text  # fix first
    assert "2 right in all 3 runs, 3 only in some" in text
    # One square per case for each side.
    assert html.count("aspect-square") == 2 * 16
    # The costly mistake: apply where the answer was skip or fix first.
    assert "Told to apply by mistake 0 of 9 answers" in text
    assert "plain chatbot: 11 of 27" in text
    assert (
        "Vorab never told a founder to apply where it would cost them weeks or money. "
        "The plain chatbot did, 11 times." in text
    )
    # Lena's own case, the chatbot's costly answers first: the incubator she can't get.
    story = visible_text(html[html.index("data-scorecard-story") : html.index("</table>")])
    assert story.index("Munich Impact Incubator") < story.index("Sage Impact")
    assert html.count('data-variant="destructive"') >= 1 + 6  # the tile, then 3 + 3 red answers
    # The demo tour's last step zooms in on this table.
    assert '<table class="table">' in html


def test_scorecard_marks_our_side_as_a_stand_in_while_the_fake_checker_runs(tmp_path, monkeypatch):
    saved_card(tmp_path, monkeypatch, "Our agent (fake checker for now)")

    assert "Stand-in until the knockout engine is merged" in client.get("/scorecard").text


def test_scorecard_drops_the_stand_in_label_once_the_real_engine_is_scored(tmp_path, monkeypatch):
    saved_card(tmp_path, monkeypatch, "Our agent: knockout on researched rules")

    assert "Stand-in until the knockout engine is merged" not in client.get("/scorecard").text


def test_landing_footer_links_to_the_scorecard():
    assert 'href="/scorecard"' in client.get("/").text
