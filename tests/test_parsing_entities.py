"""Values and attributes the sensor and binary-sensor entities read
(REQ-022, REQ-024, REQ-026).

The entity classes hold no logic; these helpers in ``parsing.py`` do.
Frames are hand-written with made-up ids.
"""

from __future__ import annotations

import pytest

DAY = {
    "period_key": "2026-12-04",
    "start_date": "2026-12-04",
    "end_date": "2026-12-04",
    "overview": {"score": 84, "rating": "Good"},
    "days_with_data": 1,
    "metrics": {
        "sleep_duration": {"value": 452, "unit": "min"},
        "heart_rate": {"value": 54.2, "unit": "bpm"},
        "breath_rate": {"value": 14.1, "unit": "br/min", "min": 12, "max": 17},
        "breathing_disturbances": {
            "value": 95,
            "unit": "s",
            "insight": "Fewer disturbances than usual.",
            "state": "normal",
            "details": {"low_seconds": 30, "high_seconds": 300, "other": 1},
            "comparisons": {"vs_prior_day": -12, "vs_prior_week": None},
        },
        "sleep_debt": {"value": 20, "unit": "min", "need": 470, "status": "balanced"},
        "consistency": {"value": 81, "unit": "%"},
    },
}


# ── Scores ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("score", "label"),
    [(95, "Excellent"), (90, "Excellent"), (84, "Good"), (80, "Good"), (79, "Fair"), (60, "Fair"), (59, "Poor"), (None, None), ("84", None), (True, None)],
)
def test_score_quality(parsing, score, label):
    assert parsing.score_quality(score) == label


def test_day_rating_prefers_api_rating(parsing):
    assert parsing.day_rating(DAY) == "Good"
    assert parsing.day_rating({"overview": {"score": 92, "rating": None}}) == "Excellent"
    assert parsing.day_rating({"overview": {"score": None, "rating": None}}) is None
    assert parsing.day_rating(None) is None


# ── Metric attributes ────────────────────────────────────────────────────


def test_range_only_when_metric_carries_it(parsing):
    # Official sample: heart_rate has value and unit only -> no attributes.
    assert parsing.metric_range_attributes(DAY, "heart_rate") == {}
    assert parsing.metric_range_attributes(DAY, "breath_rate") == {
        "min": 12,
        "max": 17,
        "range": "12 - 17",
    }
    half = {"metrics": {"heart_rate": {"value": 50, "min": 44}}}
    assert parsing.metric_range_attributes(half, "heart_rate") == {"min": 44}
    wrong = {"metrics": {"heart_rate": {"value": 50, "min": "44", "max": True}}}
    assert parsing.metric_range_attributes(wrong, "heart_rate") == {}
    assert parsing.metric_range_attributes(None, "heart_rate") == {}


def test_breathing_disturbance_attributes_without_ahi(parsing):
    attrs = parsing.metric_attributes(
        DAY,
        "breathing_disturbances",
        keys=("state",),
        detail_keys=("low_seconds", "high_seconds"),
    )
    assert attrs == {
        "insight": "Fewer disturbances than usual.",
        "state": "normal",
        "low_seconds": 30,
        "high_seconds": 300,
        "vs_prior_day": -12,
    }
    assert "ahi" not in attrs


def test_sleep_debt_attributes(parsing):
    attrs = parsing.metric_attributes(DAY, "sleep_debt", keys=("need", "status"))
    assert attrs == {"need": 470, "status": "balanced"}


def test_metric_attributes_missing(parsing):
    assert parsing.metric_attributes(DAY, "consistency") == {}
    assert parsing.metric_attributes(DAY, "hrv") == {}
    assert parsing.metric_attributes(None, "hrv") == {}
    bad = {"metrics": {"consistency": {"value": 1, "comparisons": "x", "details": 3}}}
    assert parsing.metric_attributes(bad, "consistency", detail_keys=("a",)) == {}


def test_period_attributes(parsing):
    week = {
        "start_date": "2026-11-29",
        "end_date": "2026-12-05",
        "days_with_data": 6,
        "overview": {"score": 81, "rating": "Good", "color": None},
        "metrics": {
            "hrv": {
                "value": 41,
                "unit": "ms",
                "comparisons": {"vs_prior_week": 3, "vs_prior_month": 5},
            },
            "unknown_metric": {"value": 1},
        },
    }
    attrs = parsing.period_attributes(week, "week")
    assert attrs == {
        "rating": "Good",
        "start_date": "2026-11-29",
        "end_date": "2026-12-05",
        "days_with_data": 6,
        "hrv": {"value": 41, "unit": "ms", "insight": None, "comparison": 3},
    }
    assert parsing.period_attributes(week, "month")["hrv"]["comparison"] == 5
    assert parsing.period_attributes(None, "week") == {}


# ── Schedule sensors ─────────────────────────────────────────────────────

NIGHT = {
    "sleep_day": "2026-12-07",
    "phases": [
        {"phase": "bedtime", "time": "22:15", "temp_c": 21},
        {"phase": "night", "time": "23:00", "temp_c": 18.5},
        {"phase": "dawn", "time": "05:45", "temp_c": 21.5},
        {"phase": "alarm", "time": "07:00", "temp_c": 25},
    ],
}


def test_schedule_sensor_values(parsing):
    assert parsing.phase_time(NIGHT, "bedtime") == "22:15"
    assert parsing.phase_time(NIGHT, "alarm") == "07:00"
    assert parsing.phase_temp(NIGHT, "bedtime") == 21
    assert parsing.phase_temp(NIGHT, "alarm") == 25
    assert parsing.night_duration_text(NIGHT) == "8h 45m"
    assert parsing.bedtime_temp_attributes(NIGHT) == {"night_temp": 18.5, "dawn_temp": 21.5}


def test_schedule_sensor_values_missing(parsing):
    assert parsing.phase_time(None, "bedtime") is None
    assert parsing.phase_temp({"phases": []}, "alarm") is None
    assert parsing.night_duration_text({"phases": NIGHT["phases"][:1]}) is None
    assert parsing.bedtime_temp_attributes(None) == {}
    partial = {"phases": [{"phase": "night", "time": "23:00", "temp_c": None}]}
    assert parsing.bedtime_temp_attributes(partial) == {}
