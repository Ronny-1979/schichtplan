import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "schichtplan"))
import shifts  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")


def dt(*a):
    return datetime(*a, tzinfo=TZ)


def opts(*items):
    return {"shifts": list(items)}


NIGHT = {"id": "nacht", "name": "Nacht", "start": "22:00", "end": "06:00", "color": "#123456"}
FRUEH = {"id": "frueh", "name": "Früh", "start": "05:30", "end": "13:30", "color": "#f59e0b"}


def test_legacy_options_are_migrated():
    old = {"frueh_name": "Morgen", "frueh_start": "06:15:00", "spaet_end": "22:00:00"}
    migrated = shifts.migrate_options(old)["shifts"]
    ids = [s["id"] for s in migrated]
    assert ids == ["frueh", "mittel", "spaet", "we1", "we2"]
    assert migrated[0]["name"] == "Morgen" and migrated[0]["start"] == "06:15"
    assert migrated[2]["end"] == "22:00"


def test_new_options_untouched():
    o = opts(NIGHT)
    assert shifts.migrate_options(o) == o


def test_overnight_runs_into_next_day():
    ev = shifts.event_for_day({"2026-12-19": "nacht"}, opts(NIGHT), date(2026, 12, 19), TZ)
    assert ev.start == dt(2026, 12, 19, 22) and ev.end == dt(2026, 12, 20, 6) and ev.name == "Nacht"


def test_off_unplanned_and_deleted_shift_have_no_event():
    o = opts(FRUEH)
    days = {"2026-12-19": "frei", "2026-12-21": "geloescht"}
    for d in (19, 20, 21):
        assert shifts.event_for_day(days, o, date(2026, 12, d), TZ) is None


def test_events_between_includes_night_shift_from_yesterday():
    o = opts(NIGHT, FRUEH)
    days = {"2026-12-19": "nacht", "2026-12-20": "frueh"}
    evs = shifts.events_between(days, o, dt(2026, 12, 20, 0), dt(2026, 12, 21, 0), TZ)
    assert [e.key for e in evs] == ["nacht", "frueh"]


def test_events_between_excludes_outside_range():
    days = {"2026-12-01": "frueh", "2026-12-31": "frueh"}
    assert shifts.events_between(days, opts(FRUEH), dt(2026, 12, 10), dt(2026, 12, 20), TZ) == []


def test_dst_change_does_not_break():
    evs = shifts.events_between({"2027-03-28": "nacht"}, opts(NIGHT), dt(2027, 3, 28), dt(2027, 3, 30), TZ)
    assert len(evs) == 1 and evs[0].end > evs[0].start


def test_month_days():
    days = {"2026-12-01": "frueh", "2027-01-01": "nacht"}
    assert shifts.month_days(days, 2026, 12) == {"2026-12-01": "frueh"}


def test_find_shift_by_id_or_name():
    o = opts(NIGHT)
    assert shifts.find_shift(o, "nacht").id == "nacht"
    assert shifts.find_shift(o, "NACHT").id == "nacht"
    assert shifts.find_shift(o, "x") is None


def test_normalize_assigns_ids_and_formats():
    out = shifts.normalize_shifts([{"name": " Bereitschaft ", "start": "08:00:00", "end": "08:30"}])
    assert out[0]["name"] == "Bereitschaft" and out[0]["start"] == "08:00"
    assert out[0]["id"].startswith("s") and out[0]["color"].startswith("#")


@pytest.mark.parametrize(
    "bad",
    [
        [{"name": "", "start": "08:00", "end": "09:00"}],
        [{"name": "frei", "start": "08:00", "end": "09:00"}],
        [{"name": "A", "start": "08:00", "end": "08:00"}],
        [{"name": "A", "start": "25:00", "end": "08:00"}],
        [{"name": "A", "start": "08:00", "end": "09:00", "color": "rot"}],
        [{"name": "A", "start": "08:00", "end": "09:00"}, {"name": "a", "start": "08:00", "end": "09:00"}],
        [{"id": "x", "name": "A", "start": "08:00", "end": "09:00"}, {"id": "x", "name": "B", "start": "08:00", "end": "09:00"}],
        [{"name": "x" * 31, "start": "08:00", "end": "09:00"}],
    ],
)
def test_normalize_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        shifts.normalize_shifts(bad)


def test_normalize_limits_count():
    many = [{"name": f"S{i}", "start": "08:00", "end": "09:00"} for i in range(13)]
    with pytest.raises(ValueError):
        shifts.normalize_shifts(many)
