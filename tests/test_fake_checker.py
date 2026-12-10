from datetime import date

from pipeline.fake_checker import check


def verdicts(answers):
    return {r.programme: r.verdict for r in check(answers)}


def test_lena_gets_the_story_verdicts_worst_first(lena):
    results = check(lena)

    assert verdicts(lena) == {
        "Munich Impact Incubator": "skip",
        "Nachhaltig wirken": "skip",
        "Women TechEU": "ask_first",
        "KfW StartGeld": "fix_first",
        "Start?Zuschuss!": "apply_less",
        "Sage Impact": "apply",
    }
    assert [r.verdict for r in results] == [
        "skip",
        "skip",
        "ask_first",
        "fix_first",
        "apply_less",
        "apply",
    ]
    assert all(r.source_url.startswith("https://") for r in results)


def test_start_zuschuss_pays_half_of_lenas_costs(lena):
    result = next(r for r in check(lena) if r.programme == "Start?Zuschuss!")

    assert result.amount == "About €10,000 now"


def test_paid_salaries_raise_start_zuschuss_to_the_maximum(lena):
    lena.costs_12_months_eur = 72_000
    lena.salaries_eur = 52_000

    result = next(r for r in check(lena) if r.programme == "Start?Zuschuss!")

    assert (result.verdict, result.amount) == ("apply", "€36,000")


def test_gbr_registration_before_the_cut_off_rules_out_start_zuschuss(lena):
    lena.first_registered = date(2024, 10, 1)

    assert verdicts(lena)["Start?Zuschuss!"] == "skip"


def test_signed_order_rules_out_kfw(lena):
    lena.orders[0].signed = True

    assert verdicts(lena)["KfW StartGeld"] == "skip"


def test_kfw_lists_both_fixes(lena):
    result = next(r for r in check(lena) if r.programme == "KfW StartGeld")

    assert result.fixes == [
        "Apply at your bank before you sign the Order for €20,000 order.",
        "All 3 owners agree to be liable.",
    ]


def test_every_programme_has_a_deadline_and_a_programme_link(lena):
    for result in check(lena):
        assert result.deadline
        assert result.programme_url.startswith("https://")
