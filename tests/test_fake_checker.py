from datetime import date

from pipeline.fake_checker import check


def verdicts(answers):
    return {r.programme: r.verdict for r in check(answers)}


def test_lena_gets_the_story_verdicts_best_first(lena):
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
        "apply",
        "apply_less",
        "fix_first",
        "ask_first",
        "skip",
        "skip",
    ]
    assert all(r.source_url.startswith("https://") for r in results)


def test_start_zuschuss_pays_half_of_lenas_costs(lena):
    result = next(r for r in check(lena) if r.programme == "Start?Zuschuss!")

    assert result.amount_eur == 10_000


def test_paid_salaries_raise_start_zuschuss_to_the_maximum(lena):
    lena.costs_12_months_eur = 72_000
    lena.salaries_eur = 52_000

    result = next(r for r in check(lena) if r.programme == "Start?Zuschuss!")

    assert (result.verdict, result.amount_eur) == ("apply", 36_000)


def test_gbr_registration_before_the_cut_off_rules_out_start_zuschuss(lena):
    lena.first_registered = date(2024, 10, 1)

    result = next(r for r in check(lena) if r.programme == "Start?Zuschuss!")

    assert result.verdict == "skip"
    assert result.better.name == "KfW StartGeld"


def test_signed_order_rules_out_kfw(lena):
    lena.orders[0].signed = True

    assert verdicts(lena)["KfW StartGeld"] == "skip"


def test_kfw_lists_both_fixes(lena):
    result = next(r for r in check(lena) if r.programme == "KfW StartGeld")

    assert [(f.id, f.text, f.done) for f in result.fixes] == [
        ("kfw-bank", "Apply at your bank before you sign the Order for €20,000 order.", False),
        ("kfw-liable", "All 3 owners agree to be liable.", False),
    ]


def test_ticking_both_kfw_fixes_turns_kfw_into_apply(lena):
    one = next(r for r in check(lena, frozenset({"kfw-bank"})) if r.programme == "KfW StartGeld")
    both = next(
        r
        for r in check(lena, frozenset({"kfw-bank", "kfw-liable"}))
        if r.programme == "KfW StartGeld"
    )

    assert (one.verdict, [f.done for f in one.fixes]) == ("fix_first", [True, False])
    assert (both.verdict, both.reason) == ("apply", "You meet the rules we checked.")


def test_kfw_deadline_follows_the_demo_date_not_the_real_one(lena):
    lena.orders[0].date = date(2026, 12, 11)

    result = next(r for r in check(lena) if r.programme == "KfW StartGeld")

    assert result.deadline == "Today"


def test_skip_cards_point_to_a_better_option(lena):
    better = {r.programme: r.better.name for r in check(lena) if r.verdict == "skip"}

    assert better == {
        "Munich Impact Incubator": "Social-Startup-Hub Bayern",
        "Nachhaltig wirken": "Sage Impact",
    }


def test_every_programme_has_a_deadline_and_a_programme_link(lena):
    for result in check(lena):
        assert result.deadline
        assert result.programme_url.startswith("https://")
