"""Pure unit tests for the fine/blacklist tier-matching logic - no DB, no event loop."""
from types import SimpleNamespace

from app.services.library_service import PolicyEngine


def tier(threshold_days, flat_fine, daily_increment=0, triggers_blacklist=False):
    return SimpleNamespace(
        threshold_days=threshold_days,
        flat_fine=flat_fine,
        daily_increment=daily_increment,
        triggers_blacklist=triggers_blacklist,
    )


DEFAULT_TIERS = [
    tier(2, 10, 0, False),
    tier(5, 50, 20, False),
    tier(10, 150, 25, False),
    tier(15, 300, 30, True),
    tier(30, 750, 50, True),
]


def test_no_fine_when_not_overdue():
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 0) == 0.0
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, -3) == 0.0


def test_no_fine_below_first_threshold():
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 1) == 0.0


def test_flat_fine_at_first_tier():
    # exactly at threshold=2, no extra days yet
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 2) == 10.0
    # still within tier 1 (< next threshold of 5)
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 4) == 10.0


def test_fine_increments_within_tier():
    # tier 2 kicks in at 5 days: 50 + 20/day beyond day 5
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 5) == 50.0
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 7) == 50.0 + 20 * 2


def test_fine_uses_highest_matching_tier():
    # 12 days overdue -> tier(10, 150, 25): 150 + 25*2
    assert PolicyEngine.calculate_fine(DEFAULT_TIERS, 12) == 200.0


def test_blacklist_not_triggered_below_threshold():
    assert PolicyEngine.is_blacklist_triggered(DEFAULT_TIERS, 14) is False


def test_blacklist_triggered_at_threshold():
    assert PolicyEngine.is_blacklist_triggered(DEFAULT_TIERS, 15) is True
    assert PolicyEngine.is_blacklist_triggered(DEFAULT_TIERS, 31) is True


def test_empty_tier_list_means_no_fine_no_blacklist():
    assert PolicyEngine.calculate_fine([], 100) == 0.0
    assert PolicyEngine.is_blacklist_triggered([], 100) is False
