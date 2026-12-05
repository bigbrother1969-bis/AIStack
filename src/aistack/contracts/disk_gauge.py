"""One data disk as the console shows it (ADR-0032, slice D2): where it stands, how bad that is, how fast it fills."""

from __future__ import annotations

from dataclasses import dataclass

NORMAL = "normal"
ALERT = "alert"
CRITICAL = "critical"
LEVELS = (NORMAL, ALERT, CRITICAL)


@dataclass(frozen=True)
class DiskGauge:
    """The space of one disk (GB), the level the thresholds of the alert give it, and the rate of the last two hours.

    `rate_gb_per_hour` and `hours_to_full` are `None` when the readings kept cannot carry a rate, or when the disk is
    not growing: an unknown rate is not said as "stable".
    """

    point: str
    total_gb: float
    used_gb: float
    level: str
    rate_gb_per_hour: float | None = None
    hours_to_full: float | None = None
    # The trend over several days (D2b): GB per day and days to full as `boot_checks.trend` gives them. `trend_known`
    # is false when the history is too short: nothing is then said of the long run, never "stable".
    rate_gb_per_day: float | None = None
    days_to_full: float | None = None
    trend_known: bool = False

    def __post_init__(self) -> None:
        if self.level not in LEVELS:
            raise ValueError(f"unknown disk level: {self.level!r}")

        if self.total_gb <= 0:
            raise ValueError("a disk has a size")

    @property
    def free_gb(self) -> float:
        return max(self.total_gb - self.used_gb, 0.0)

    @property
    def percent(self) -> float:
        return min(max(100.0 * self.used_gb / self.total_gb, 0.0), 100.0)
