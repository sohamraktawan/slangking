from datetime import date

from slangking.detector import Thresholds, assess, lead_time_stats
from slangking.schemas import TermStatus

TH = Thresholds(recent_days=3, rising_growth=2.0, min_daily_volume=20, mainstream_daily_volume=2000)


def test_flat_term_is_tracking():
    assert assess([30, 32, 29, 31, 30, 28], TH).status == TermStatus.TRACKING


def test_accelerating_term_is_rising():
    r = assess([5, 8, 12, 20, 35, 60], TH)
    assert r.status == TermStatus.RISING and r.growth > 2


def test_accelerating_but_too_quiet_is_not_flagged():
    assert assess([1, 1, 2, 5, 8, 12], TH).status == TermStatus.TRACKING


def test_high_volume_is_mainstream():
    assert assess([3000, 3100, 2900, 3000, 3050, 2950], TH).status == TermStatus.MAINSTREAM


def test_short_history_never_flags_rising():
    assert assess([0, 50], TH).status == TermStatus.TRACKING


def test_lead_time_stats_only_counts_terms_that_went_mainstream():
    st = lead_time_stats(
        [
            (date(2026, 11, 1), date(2026, 11, 11)),  # 10 days
            (date(2026, 11, 5), date(2026, 11, 9)),  # 4 days
            (date(2026, 11, 7), None),  # flagged, not mainstream (yet)
        ]
    )
    assert (st.flagged, st.went_mainstream, st.avg_lead_days, st.median_lead_days) == (3, 2, 7, 7)
    assert round(st.hit_rate, 2) == 0.67
