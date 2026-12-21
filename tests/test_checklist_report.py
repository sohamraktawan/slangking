"""The experiment report's helpers (analysis only; nothing here feeds a decision)."""

from slangking.checklist_report import _rising_weeks, expected_verdict, guide_answer

KNOBS = {"growth_weeks": 2, "max_top_share": 0.5, "novelty_min": 5}


def test_guide_answer() -> None:
    assert guide_answer("growth", {"weekly_mentions": [0, 3, 9, 21]}, KNOBS) == "yes"
    assert guide_answer("growth", {"weekly_mentions": [9, 9, 21]}, KNOBS) == "no"  # 1 week
    assert guide_answer("concentration", {"top_account_share": 0.8}, KNOBS) == "yes"
    assert guide_answer("novelty", {"novelty_ratio": None}, KNOBS) is None  # no history
    assert guide_answer("growth", {}, KNOBS) is None  # tool not called
    v2 = {"min_growth_ratio": 2}
    assert guide_answer("growth", {"growth_ratio": 31.0}, v2) == "yes"
    assert guide_answer("growth", {"growth_ratio": 1.2}, v2) == "no"
    assert guide_answer("meaning_clear", {}, KNOBS) is None  # no knob


def test_rising_weeks_and_expected_verdict() -> None:
    assert _rising_weeks([1, 5, 3, 4, 8]) == 2 and _rising_weeks([3]) == 0
    assert expected_verdict("rising early, then fizzles after ~day 9") == "rising"
    assert expected_verdict("not_rising: a typo of 'hallucinating'") == "not_rising"
