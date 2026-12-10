import json

from fastapi.testclient import TestClient

import app as app_module
from app import app

client = TestClient(app)


def test_scorecard_page_shows_each_system_out_of_the_total():
    response = client.get("/scorecard")

    assert response.status_code == 200
    assert "Plain chatbot, one prompt" in response.text
    assert "3–4 of 16" in response.text
    assert "13 of 16" in response.text
    assert "Start?Zuschuss!" in response.text


def test_scorecard_marks_our_side_as_a_stand_in_while_the_fake_checker_runs():
    assert "Stand-in until the knockout engine is merged" in client.get("/scorecard").text


def test_scorecard_drops_the_stand_in_label_once_the_real_engine_is_scored(tmp_path, monkeypatch):
    card = json.loads(app_module.SCORECARD_PATH.read_text())
    card["systems"]["ours"]["label"] = "Our agent"
    path = tmp_path / "scorecard.json"
    path.write_text(json.dumps(card))
    monkeypatch.setattr(app_module, "SCORECARD_PATH", path)

    assert "Stand-in until the knockout engine is merged" not in client.get("/scorecard").text


def test_landing_footer_links_to_the_scorecard():
    assert 'href="/scorecard"' in client.get("/").text
