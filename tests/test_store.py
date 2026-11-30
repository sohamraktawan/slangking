from datetime import date

from slangking.detector import Reading
from slangking.schemas import DecodedSlang, TermStatus

D = date(2026, 12, 1)


def _add(store, term):
    store.add_term(
        DecodedSlang(
            term=term, meaning="m", part_of_speech="n", vibe="neutral", example="e", confidence=0.9
        ),
        first_seen=D,
    )


def test_flag_date_is_write_once_and_mainstream_is_terminal(store):
    _add(store, "aura farming")
    rising = Reading(TermStatus.RISING, 3.0, 50)
    main = Reading(TermStatus.MAINSTREAM, 1.0, 5000)
    calm = Reading(TermStatus.TRACKING, 1.0, 30)

    assert store.apply_reading("aura farming", rising, date(2026, 12, 2)) == (True, False)
    assert store.apply_reading("aura farming", rising, date(2026, 12, 3)) == (False, False)
    assert store.apply_reading("aura farming", main, date(2026, 12, 9)) == (False, True)
    assert store.apply_reading("aura farming", calm, date(2026, 12, 10)) == (False, False)

    rec = store.get("aura farming")
    assert rec.status == TermStatus.MAINSTREAM
    assert (rec.first_flagged, rec.mainstream_at) == (date(2026, 12, 2), date(2026, 12, 9))
    assert store.watchlist(10) == []
    assert store.lead_time_stats().avg_lead_days == 7


def test_already_mainstream_term_is_not_counted_as_a_catch(store):
    _add(store, "rizz")
    store.apply_reading("rizz", Reading(TermStatus.MAINSTREAM, 1, 5000), D)
    st = store.lead_time_stats()
    assert (st.flagged, st.avg_lead_days) == (0, None)


def test_series_returns_days_before_as_of_oldest_first(store):
    _add(store, "x")
    store.upsert_counts("x", [(date(2026, 11, d), d) for d in range(20, 31)])
    assert store.series("x", date(2026, 11, 30), 3) == [27, 28, 29]
