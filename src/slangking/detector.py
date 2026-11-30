"""Pure trend-detection logic: is a term rising, mainstream, or neither?

Rising   = recent avg volume >= rising_growth x baseline avg, and >= min_daily_volume,
           but still below mainstream_daily_volume.
Mainstream = recent avg volume >= mainstream_daily_volume.

"Lead time" is the number of days between SlangKing first flagging a term as rising and
the term crossing the mainstream threshold: the number behind the pitch.
"""

from dataclasses import dataclass
from datetime import date
from statistics import mean, median

from slangking.config import Settings
from slangking.schemas import LeadTimeStats, TermStatus


@dataclass(frozen=True)
class Thresholds:
    recent_days: int = 3
    rising_growth: float = 2.0
    min_daily_volume: int = 20
    mainstream_daily_volume: int = 2000

    @classmethod
    def from_settings(cls, s: Settings) -> "Thresholds":
        return cls(s.recent_days, s.rising_growth, s.min_daily_volume, s.mainstream_daily_volume)


@dataclass(frozen=True)
class Reading:
    status: TermStatus
    growth: float
    recent_volume: float


def assess(counts: list[int], th: Thresholds) -> Reading:
    """Classify a term from its daily counts (oldest first, complete days only)."""
    if len(counts) <= th.recent_days:  # not enough history for a baseline
        recent = mean(counts) if counts else 0.0
        status = TermStatus.MAINSTREAM if recent >= th.mainstream_daily_volume else None
        return Reading(status or TermStatus.TRACKING, 1.0, recent)

    recent = mean(counts[-th.recent_days :])
    baseline = mean(counts[: -th.recent_days])
    growth = (recent + 1) / (baseline + 1)  # +1 smooths zero baselines

    if recent >= th.mainstream_daily_volume:
        status = TermStatus.MAINSTREAM
    elif growth >= th.rising_growth and recent >= th.min_daily_volume:
        status = TermStatus.RISING
    else:
        status = TermStatus.TRACKING
    return Reading(status, round(growth, 3), round(recent, 1))


def lead_time_stats(pairs: list[tuple[date, date | None]]) -> LeadTimeStats:
    """pairs = (first_flagged, mainstream_at) for every term that was ever flagged."""
    leads = [(m - f).days for f, m in pairs if m is not None and m >= f]
    return LeadTimeStats(
        flagged=len(pairs),
        went_mainstream=len(leads),
        avg_lead_days=round(mean(leads), 1) if leads else None,
        median_lead_days=median(leads) if leads else None,
    )
