"""App usage totals (the sampler itself is Windows-only; the sums are not)."""

from datetime import date

import pytest

from ultron.server import app_tracker


@pytest.fixture
def used(monkeypatch, tmp_path):
    """Records {app: minutes} for today in a throwaway database."""
    monkeypatch.setattr(app_tracker, "DB_PATH", tmp_path / "app_usage.db")

    def record(minutes, day=None):
        day = day or date.today().isoformat()
        with app_tracker._db() as con:
            con.executemany(
                "INSERT INTO usage VALUES (?, ?, ?)",
                [(day, app, m * 60) for app, m in minutes.items()],
            )

    return record


@pytest.mark.parametrize("top", [5, 10])
def test_the_total_counts_apps_that_are_not_listed(used, top):
    used({f"App {i}": 60 for i in range(12)})
    got = app_tracker.usage("today", top)
    assert len(got["apps"]) == top
    assert got["total_minutes"] == 12 * 60


def test_the_total_is_for_the_asked_day_only(used):
    used({"Chrome": 30, "Word": 15})
    used({"Chrome": 500}, day="2026-01-02")
    assert app_tracker.usage("today")["total_minutes"] == 45
    assert app_tracker.usage("2026-01-02")["total_minutes"] == 500


def test_a_day_without_usage_totals_zero(used):
    got = app_tracker.usage("2026-01-02")
    assert got["total_minutes"] == 0 and got["apps"] == []
