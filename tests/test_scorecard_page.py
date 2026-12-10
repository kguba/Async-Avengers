import json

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

    assert response.status_code == 200
    assert "Plain chatbot, one prompt" in response.text
    assert f"{chatbot['right_min']}–{chatbot['right_max']} of {card['total']}" in response.text
    assert f"{ours['right_min']} of {card['total']}" in response.text
    assert "Start?Zuschuss!" in response.text


def test_scorecard_marks_our_side_as_a_stand_in_while_the_fake_checker_runs(tmp_path, monkeypatch):
    saved_card(tmp_path, monkeypatch, "Our agent (fake checker for now)")

    assert "Stand-in until the knockout engine is merged" in client.get("/scorecard").text


def test_scorecard_drops_the_stand_in_label_once_the_real_engine_is_scored(tmp_path, monkeypatch):
    saved_card(tmp_path, monkeypatch, "Our agent: knockout on researched rules")

    assert "Stand-in until the knockout engine is merged" not in client.get("/scorecard").text


def test_landing_footer_links_to_the_scorecard():
    assert 'href="/scorecard"' in client.get("/").text
