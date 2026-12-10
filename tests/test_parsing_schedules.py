"""Schedules (GET /v1/schedules) and offsets (REQ-022, REQ-023).

Frames follow the official sample's shape with made-up ids.
"""

from __future__ import annotations

import copy

import pytest

USER = "user-test-a"
PARTNER = "user-test-b"
MONDAY = "2026-12-07"  # a Monday
SATURDAY = "2026-12-05"


def _phases(bedtime=("22:15", 21), night=("23:00", 18.5), dawn=("05:45", 21.5), alarm=("07:00", 25)):
    return [
        {"phase": "bedtime", "time": bedtime[0], "temp_c": bedtime[1]},
        {"phase": "night", "time": night[0], "temp_c": night[1]},
        {"phase": "dawn", "time": dawn[0], "temp_c": dawn[1]},
        {"phase": "alarm", "time": alarm[0], "temp_c": alarm[1]},
    ]


WEEK = [
    {"day": day, "enabled": True, "alarm_enabled": True, "phases": _phases()}
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
]
WEEK[4]["phases"] = _phases(dawn=("06:45", 21.5), alarm=("08:00", 25))  # friday
WEEK[5]["phases"] = _phases(dawn=("06:45", 21.5), alarm=("08:00", 25))  # saturday
WEEK[6]["enabled"] = False  # sunday


def _body(today=MONDAY, nights=None, user=USER):
    schedule = {
        "user_id": user,
        "timezone": "America/New_York",
        "today": today,
        "week": copy.deepcopy(WEEK),
    }
    if nights is not None:
        schedule["nights"] = nights
    return {"schedules": {user: schedule}}


def test_example_mapping_monday(parsing):
    schedule = parsing.schedule_for_user(_body(), USER)
    night = parsing.tonight(schedule)
    assert night["day"] == "monday"
    bedtime = parsing.phase(night, "bedtime")
    alarm = parsing.phase(night, "alarm")
    assert bedtime == {"time": "22:15", "temp_c": 21}
    assert alarm == {"time": "07:00", "temp_c": 25}
    minutes = parsing.schedule_duration(bedtime["time"], alarm["time"])
    assert minutes == 525
    assert parsing.minutes_to_hm(minutes) == "8h 45m"
    night_c = parsing.phase(night, parsing.PHASE_FOR_OFFSET_KEY["phase_1_temp_offset"])["temp_c"]
    assert night_c == 18.5
    # 18.5 °C is nearest to 19 °C (-5) in the default table.
    assert parsing.celsius_to_offset(night_c) == -5
    assert parsing.schedule_day_name(schedule) == "monday"


def test_night_override_wins(parsing):
    nights = [
        {"sleep_day": MONDAY, "enabled": True, "alarm_enabled": True, "phases": _phases(alarm=("08:30", 25))},
        {"sleep_day": "2026-12-08", "enabled": True, "alarm_enabled": True, "phases": _phases()},
    ]
    night = parsing.tonight(parsing.schedule_for_user(_body(nights=nights), USER))
    assert night["sleep_day"] == MONDAY
    assert parsing.phase(night, "alarm")["time"] == "08:30"


def test_nights_without_today_fall_back_to_week(parsing):
    nights = [{"sleep_day": "2026-12-08", "phases": _phases(alarm=("09:00", 25))}]
    night = parsing.tonight(parsing.schedule_for_user(_body(nights=nights), USER))
    assert night["day"] == "monday"
    assert parsing.phase(night, "alarm")["time"] == "07:00"


def test_week_fallback_with_no_nights(parsing):
    night = parsing.tonight(parsing.schedule_for_user(_body(today=SATURDAY), USER))
    assert night["day"] == "saturday"
    assert parsing.phase(night, "alarm") == {"time": "08:00", "temp_c": 25}


def test_enabled_comes_from_tonight(parsing):
    schedule = parsing.schedule_for_user(_body(today="2026-12-06"), USER)  # Sunday
    assert parsing.tonight(schedule)["enabled"] is False


def test_missing_user_gives_none(parsing):
    assert parsing.schedule_for_user(_body(), "user-test-x") is None
    assert parsing.tonight(None) is None
    assert parsing.phase(None, "bedtime") is None


def test_only_schedule_when_user_unknown(parsing):
    assert parsing.schedule_for_user(_body(), None)["user_id"] == USER
    two = _body()
    two["schedules"][PARTNER] = copy.deepcopy(two["schedules"][USER])
    assert parsing.schedule_for_user(two, None) is None
    assert parsing.schedule_for_user(two, PARTNER) is not None


@pytest.mark.parametrize("body", [None, [], {}, {"schedules": None}, {"schedules": {}}, {"schedules": []}])
def test_bad_bodies(parsing, body):
    assert parsing.schedule_for_user(body, USER) is None


@pytest.mark.parametrize("today", [None, "", "not-a-date", 20261207, "2026-13-40"])
def test_bad_today(parsing, today):
    body = _body()
    body["schedules"][USER]["today"] = today
    schedule = parsing.schedule_for_user(body, USER)
    assert parsing.tonight(schedule) is None
    assert parsing.schedule_day_name(schedule) is None


def test_phase_missing_and_bad_values(parsing):
    night = {"phases": [{"phase": "bedtime", "time": 2215, "temp_c": "21"}, "junk"]}
    assert parsing.phase(night, "bedtime") == {"time": None, "temp_c": None}
    assert parsing.phase(night, "alarm") is None


def test_week_entry(parsing):
    schedule = parsing.schedule_for_user(_body(), USER)
    assert parsing.week_entry(schedule, "Friday")["phases"][3]["time"] == "08:00"
    assert parsing.week_entry(schedule, "funday") is None
    assert parsing.week_entry(schedule, None) is None


def test_phase_map(parsing):
    assert parsing.PHASE_FOR_OFFSET_KEY == {
        "bedtime_temp_offset": "bedtime",
        "phase_1_temp_offset": "night",
        "phase_2_temp_offset": "dawn",
        "wakeup_temp_offset": "alarm",
    }
    assert set(parsing.PHASE_FOR_OFFSET_KEY.values()) == set(parsing.PHASES)


@pytest.mark.parametrize(
    ("bedtime", "alarm", "expected"),
    [
        ("22:15", "07:00", 525),
        ("23:00", "23:00", 1440),
        ("01:00", "09:30", 510),
        ("22:15", None, None),
        ("bad", "07:00", None),
        ("25:00", "07:00", None),
        (None, None, None),
    ],
)
def test_schedule_duration(parsing, bedtime, alarm, expected):
    assert parsing.schedule_duration(bedtime, alarm) == expected


# ---------------------------------------------------------------------------
# Offsets (default table; same rule as 1.x entity.py)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("celsius", "offset"),
    [(10, -10), (27.5, 0), (45, 10), (21, -4), (25, -2), (5, -10), (50, 10), (None, None), ("21", None)],
)
def test_celsius_to_offset(parsing, celsius, offset):
    assert parsing.celsius_to_offset(celsius) == offset


@pytest.mark.parametrize(
    ("offset", "celsius"),
    [(-10, 10), (0, 27.5), (10, 45), (-5, 19), (4, 33.5), (-15, 10), (15, 45), (None, None), (True, None)],
)
def test_offset_to_celsius(parsing, offset, celsius):
    assert parsing.offset_to_celsius(offset) == celsius


def test_offset_round_trip(parsing):
    for row in parsing.DEFAULT_RELATIVE_TEMP_TABLE:
        assert parsing.celsius_to_offset(parsing.offset_to_celsius(row["in"])) == row["in"]


def test_custom_table_and_bad_table(parsing):
    table = [{"in": -1, "out": 20}, {"in": 1, "out": 30}]
    assert parsing.celsius_to_offset(24, table) == -1
    assert parsing.offset_to_celsius(1, table) == 30
    # An unusable table falls back to the default one.
    assert parsing.offset_to_celsius(0, [{"in": "x"}]) == 27.5
    assert parsing.offset_to_celsius(0, "junk") == 27.5


def test_default_table_matches_1x_values(parsing):
    assert len(parsing.DEFAULT_RELATIVE_TEMP_TABLE) == 21
    assert [row["in"] for row in parsing.DEFAULT_RELATIVE_TEMP_TABLE] == list(range(-10, 11))
