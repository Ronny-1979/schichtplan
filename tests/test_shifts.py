import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "schichtplan"))
import shifts  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
OPTS = {"spaet_start": "22:00:00", "spaet_end": "06:00"}


def dt(*a):
    return datetime(*a, tzinfo=TZ)


def test_defaults_and_custom_times():
    assert shifts.shift_info({}, "frueh").start.hour == 5
    info = shifts.shift_info(OPTS, "spaet")
    assert (info.start.hour, info.end.hour) == (22, 6)


def test_overnight_runs_into_next_day():
    ev = shifts.event_for_day({"2026-12-19": "spaet"}, OPTS, date(2026, 12, 19), TZ)
    assert ev.start == dt(2026, 12, 19, 22) and ev.end == dt(2026, 12, 20, 6)


def test_off_and_unplanned_have_no_event():
    days = {"2026-12-19": "frei"}
    assert shifts.event_for_day(days, {}, date(2026, 12, 19), TZ) is None
    assert shifts.event_for_day(days, {}, date(2026, 12, 20), TZ) is None


def test_events_between_includes_night_shift_from_yesterday():
    days = {"2026-12-19": "spaet", "2026-12-20": "frueh"}
    evs = shifts.events_between(days, OPTS, dt(2026, 12, 20, 0), dt(2026, 12, 21, 0), TZ)
    assert [e.key for e in evs] == ["spaet", "frueh"]


def test_events_between_excludes_outside_range():
    days = {"2026-12-01": "frueh", "2026-12-31": "frueh"}
    evs = shifts.events_between(days, {}, dt(2026, 12, 10), dt(2026, 12, 20), TZ)
    assert evs == []


def test_dst_change_does_not_break():
    days = {"2027-03-28": "spaet"}
    evs = shifts.events_between(days, OPTS, dt(2027, 3, 28), dt(2027, 3, 30), TZ)
    assert len(evs) == 1 and evs[0].end > evs[0].start


def test_month_days():
    days = {"2026-12-01": "frueh", "2027-01-01": "spaet"}
    assert shifts.month_days(days, 2026, 12) == {"2026-12-01": "frueh"}


def test_weekend_shifts_exist_with_defaults():
    assert shifts.SHIFT_KEYS[-2:] == ("we1", "we2")
    ev = shifts.event_for_day({"2026-12-19": "we2"}, {"we2_end": "02:00"}, date(2026, 12, 19), TZ)
    assert ev.name == "WE Spät" and ev.end == dt(2026, 12, 20, 2)
    assert shifts.shift_info({}, "we1").start.hour == 6
