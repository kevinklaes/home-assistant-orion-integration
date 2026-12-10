"""Insights (GET /v1/insights) (REQ-024).

Frames follow the official sample's shape with made-up ids.
"""

from __future__ import annotations

import copy

import pytest

EMPTY = {"range": {"start_date": None, "end_date": None, "count": 0}, "data": {}, "overview": {}}

SAMPLE = {
    "user_id": "user-test-a",
    "timezone": "America/Los_Angeles",
    "granularities": {
        "day": {
            "range": {"start_date": "2026-12-04", "end_date": "2026-12-04", "count": 1},
            "data": {
                "2026-12-04": {
                    "period_key": "2026-12-04",
                    "granularity": "day",
                    "start_date": "2026-12-04",
                    "end_date": "2026-12-04",
                    "overview": {"score": 84, "rating": "Good"},
                    "days_with_data": 1,
                    "metrics": {
                        "sleep_duration": {"value": 452, "unit": "min"},
                        "heart_rate": {"value": 54.2, "unit": "bpm"},
                    },
                    "sessions": [
                        {
                            "session_id": "session-test-1",
                            "zone_id": "zone_a",
                            "is_in_progress": False,
                            "start_time": "2026-12-04T06:42:00.000Z",
                            "end_time": "2026-12-04T14:30:00.000Z",
                            "user_rating": None,
                        }
                    ],
                }
            },
            "overview": {"2026-12-04": {"score": 84, "rating": "Good"}},
        },
        "week": copy.deepcopy(EMPTY),
        "month": copy.deepcopy(EMPTY),
    },
}


def sample():
    return copy.deepcopy(SAMPLE)


def _day(key, score=None, rating=None, days_with_data=1, metrics=None, sessions=None):
    period = {
        "period_key": key,
        "overview": {"score": score, "rating": rating},
        "days_with_data": days_with_data,
        "metrics": metrics or {},
    }
    if sessions is not None:
        period["sessions"] = sessions
    return period


def test_official_sample_values(parsing):
    day = parsing.latest_day(sample())
    assert parsing.day_score(day) == (84, "Good")
    total = parsing.sleep_stage_minutes(day, "total")
    assert total == 452
    assert parsing.minutes_to_hm(total) == "7h 32m"
    assert parsing.metric_value(day, "heart_rate") == 54.2
    assert parsing.metric(day, "heart_rate") == {"value": 54.2, "unit": "bpm"}
    assert parsing.metric_value(day, "hrv") is None
    assert parsing.metric(day, "consistency") is None


def test_empty_week_and_month_give_none(parsing):
    body = sample()
    assert parsing.period_score(body, "week") is None
    assert parsing.period_score(body, "month") is None
    assert parsing.latest_period(body, "week") is None


def test_empty_latest_week_uses_scored_earlier_week(parsing):
    # Plan review: with anchor = tomorrow the newest week can be empty.
    body = sample()
    body["granularities"]["week"] = {
        "range": {"start_date": "2026-11-29", "end_date": "2026-12-12", "count": 2},
        "data": {
            "2026-11-29": _day("2026-11-29", score=78, rating="Fair", days_with_data=7),
            "2026-12-06": _day("2026-12-06", score=None, days_with_data=0),
        },
        "overview": {"2026-11-29": {"score": 78, "rating": "Fair"}, "2026-12-06": {"score": None, "rating": None}},
    }
    assert parsing.period_score(body, "week") == 78
    assert parsing.latest_period(body, "week")["period_key"] == "2026-11-29"


def test_period_score_from_overview_map(parsing):
    body = sample()
    body["granularities"]["month"] = {
        "data": {"2026-12": {"period_key": "2026-12", "days_with_data": 5}},
        "overview": {"2026-12": {"score": 81, "rating": "Good"}},
    }
    assert parsing.period_score(body, "month") == 81


def test_latest_day_skips_null_score_days(parsing):
    body = sample()
    data = body["granularities"]["day"]["data"]
    data["2026-12-05"] = _day("2026-12-05", score=None, days_with_data=0)
    data["2026-12-06"] = _day("2026-12-06", score=None, days_with_data=1)
    assert parsing.latest_day(body)["period_key"] == "2026-12-04"


def test_latest_day_without_scores_uses_latest_with_data(parsing):
    body = {
        "granularities": {
            "day": {
                "data": {
                    "2026-12-04": _day("2026-12-04", days_with_data=1),
                    "2026-12-05": _day("2026-12-05", days_with_data=1),
                    "2026-12-06": _day("2026-12-06", days_with_data=0),
                }
            }
        }
    }
    assert parsing.latest_day(body)["period_key"] == "2026-12-05"
    assert parsing.day_score(parsing.latest_day(body)) == (None, None)


@pytest.mark.parametrize(
    "body",
    [None, [], {}, {"granularities": None}, {"granularities": {"day": EMPTY}}, {"granularities": {"day": {"data": []}}}],
)
def test_missing_insights_give_none(parsing, body):
    assert parsing.latest_day(body) is None
    assert parsing.period_score(body, "week") is None
    assert parsing.sessions(body) == []
    assert parsing.day_score(None) == (None, None)
    assert parsing.metric_value(None, "heart_rate") is None
    assert parsing.sleep_stage_minutes(None, "total") is None


# ---------------------------------------------------------------------------
# Sleep stages: documented in prose only, read defensively
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "duration",
    [
        {"value": 452, "deep": 80, "rem": 95, "light": 250, "awake": 27},
        {"value": 452, "deep_sleep": 80, "rem_sleep": 95, "light_sleep": 250, "awake_time": 27},
        {"value": 452, "details": {"deep": 80, "rem": 95, "light": 250, "awake": 27}},
        {"value": 452, "details": {"deep_sleep": 80, "rem_sleep": 95, "light_sleep": 250, "awake": 27}},
        {"value": 452, "stages": {"deep": 80, "rem": 95, "light": 250, "awake": 27}},
    ],
    ids=["flat", "flat-suffixed", "details", "details-suffixed", "stages"],
)
def test_stage_minutes_tolerated_shapes(parsing, duration):
    period = {"metrics": {"sleep_duration": duration}}
    assert parsing.sleep_stage_minutes(period, "total") == 452
    assert parsing.sleep_stage_minutes(period, "deep") == 80
    assert parsing.sleep_stage_minutes(period, "rem") == 95
    assert parsing.sleep_stage_minutes(period, "light") == 250
    assert parsing.sleep_stage_minutes(period, "awake") == 27


@pytest.mark.parametrize(
    "duration",
    [
        {"value": 452},
        {"value": 452, "deep": "80", "details": {"deep": None}, "stages": [80]},
        {"value": 452, "deep": True},
        {"value": 452, "deep": {"value": 80}},
    ],
)
def test_stage_minutes_none_otherwise(parsing, duration):
    period = {"metrics": {"sleep_duration": duration}}
    assert parsing.sleep_stage_minutes(period, "deep") is None


def test_unknown_stage(parsing):
    period = {"metrics": {"sleep_duration": {"value": 452, "nap": 10}}}
    assert parsing.sleep_stage_minutes(period, "nap") is None


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def test_sessions_from_sample_not_in_progress(parsing):
    found = parsing.sessions(sample())
    assert [s["session_id"] for s in found] == ["session-test-1"]
    assert parsing.session_in_progress(found) is False


def test_session_in_progress_flag(parsing):
    session = {"session_id": "s-2", "is_in_progress": True, "start_time": "2026-12-05T05:00:00Z", "end_time": None}
    assert parsing.session_in_progress([session]) is True


def test_session_in_progress_from_null_end_time(parsing):
    session = {"session_id": "s-3", "start_time": "2026-12-05T05:00:00Z", "end_time": None}
    assert parsing.session_in_progress([session]) is True


def test_sessions_across_days(parsing):
    body = sample()
    body["granularities"]["day"]["data"]["2026-12-05"] = _day(
        "2026-12-05",
        sessions=[{"session_id": "s-4", "is_in_progress": True, "start_time": "2026-12-05T05:00:00Z", "end_time": None}],
    )
    found = parsing.sessions(body)
    assert [s["session_id"] for s in found] == ["session-test-1", "s-4"]
    assert parsing.session_in_progress(found) is True


@pytest.mark.parametrize(
    "session",
    [
        {"session_id": "s", "start_time": "2026-12-05T05:00:00Z", "end_time": "2026-12-05T06:00:00Z"},
        {"session_id": "s", "start_time": None, "end_time": None},
        {"session_id": "s", "is_in_progress": "yes"},
        {"session_id": "s", "start_time": "2026-12-05T05:00:00Z"},
    ],
)
def test_not_in_progress(parsing, session):
    assert parsing.session_in_progress([session, "junk"]) is False


def test_no_sessions_answer_is_none(parsing):
    assert parsing.session_in_progress(None) is None
    assert parsing.session_in_progress([]) is False


# ---------------------------------------------------------------------------
# Formats
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "text"),
    [(452, "7h 32m"), (525, "8h 45m"), (45, "45m"), (60, "1h 0m"), (0, "0m"), (89.6, "1h 30m"), (None, None), ("5", None)],
)
def test_minutes_to_hm(parsing, minutes, text):
    assert parsing.minutes_to_hm(minutes) == text


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(125, "2m 5s"), (45, "45s"), (60, "1m 0s"), (0, "0s"), (None, None), (False, None)],
)
def test_seconds_to_ms(parsing, seconds, text):
    assert parsing.seconds_to_ms(seconds) == text
