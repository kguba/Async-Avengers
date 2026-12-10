from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_demo_page_shows_six_programmes():
    response = client.get("/demo")

    assert response.status_code == 200
    assert response.text.count('<article class="card') == 6


def test_gbr_twist_rules_out_start_zuschuss_and_marks_it_changed():
    response = client.post(
        "/demo/check",
        data={"paid_salaries": "true", "gbr_since_2024": "true", "prev_start-zuschuss": "apply"},
    )

    assert "Ruled out" in response.text
    assert ">Changed</span>" in response.text
