from datetime import date, datetime, timezone

from backend.checklists import checklist_status, club_today, compute_checklist_dates


def test_november_20_deadlines():
    assert [day.day for day in compute_checklist_dates(date(2026, 11, 20)).values()] == [13, 15, 19, 20]


def test_month_year_and_leap_boundaries():
    assert compute_checklist_dates(date(2024, 3, 1))["story_before"] == date(2024, 2, 29)
    assert compute_checklist_dates(date(2026, 1, 1))["flyer"] == date(2025, 12, 25)


def test_today_is_not_late():
    today = date(2026, 11, 20)
    assert not checklist_status(today, None, today)["late"]
    assert checklist_status(date(2026, 11, 19), None, today)["late"]


def test_completed_item_is_not_late():
    assert not checklist_status(date(2026, 11, 19), "completed", date(2026, 11, 20))["late"]


def test_club_timezone_date_boundary():
    now = datetime(2026, 11, 20, 3, tzinfo=timezone.utc)
    assert club_today(now, "America/Detroit") == date(2026, 11, 19)
