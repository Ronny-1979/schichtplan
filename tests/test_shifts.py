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
    assert shifts.month_days(days, 2026, 12) == {"2026-12-01": ["frueh"]}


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


# ---- Orte (ohne feste Zeiten, nur Beginn beim Eintragen)
PLACE = {"id": "pjob2", "name": "Zweitjob", "end": "23:00", "color": "#22c55e"}


def popts():
    return {"shifts": [FRUEH], "places": [PLACE]}


def test_place_event_uses_given_start_and_default_end():
    ev = shifts.event_for_day({"2026-12-19": "pjob2@18:30"}, popts(), date(2026, 12, 19), TZ)
    assert ev.start == dt(2026, 12, 19, 18, 30) and ev.end == dt(2026, 12, 19, 23)
    assert ev.name == "Zweitjob" and ev.location == "Zweitjob" and ev.color == "#22c55e"


def test_place_start_after_end_falls_back_to_one_hour():
    ev = shifts.event_for_day({"2026-12-19": "pjob2@23:30"}, popts(), date(2026, 12, 19), TZ)
    assert ev.end - ev.start == shifts.timedelta(hours=1)


def test_deleted_place_or_bad_time_gives_no_event():
    for value in ("gone@08:00", "pjob2@xx"):
        assert shifts.event_for_day({"2026-12-19": value}, popts(), date(2026, 12, 19), TZ) is None


def test_place_and_shift_on_different_days_in_range():
    days = {"2026-12-19": "frueh", "2026-12-20": "pjob2@10:00"}
    evs = shifts.events_between(days, popts(), dt(2026, 12, 19), dt(2026, 12, 21), TZ)
    assert [e.name for e in evs] == ["Früh", "Zweitjob"]


def test_place_value_and_find_place():
    assert shifts.place_value("pjob2", "08:05") == "pjob2@08:05"
    assert shifts.find_place(popts(), "zweitjob").id == "pjob2"


def test_normalize_places_defaults_and_errors():
    out = shifts.normalize_places([{"name": " Laden "}])
    assert out[0]["name"] == "Laden" and out[0]["end"] == "23:00" and out[0]["id"].startswith("p")
    with pytest.raises(ValueError):
        shifts.normalize_places([{"name": "frei"}])
    with pytest.raises(ValueError):
        shifts.normalize_places([{"name": "A"}, {"name": "a"}])
    with pytest.raises(ValueError):
        shifts.normalize_places([{"name": "A", "end": "99:00"}])


def test_names_must_be_unique_across_shifts_and_places():
    with pytest.raises(ValueError):
        shifts.check_unique_names([FRUEH], [{"id": "p1", "name": "früh"}])
    shifts.check_unique_names([FRUEH], [{"id": "p1", "name": "Laden"}])


# --- mehrere Einträge pro Tag -------------------------------------------------
as_list = shifts.as_list
events_for_day = shifts.events_for_day
merge_entry = shifts.merge_entry
remove_entry = shifts.remove_entry


def test_as_list_legacy():
    assert as_list("frueh") == ["frueh"]
    assert as_list(["a", "b@08:00"]) == ["a", "b@08:00"]
    assert as_list(None) == []


def test_merge_shift_then_place():
    v = merge_entry([], "frueh")
    v = merge_entry(v, "pjob@15:00")
    assert v == ["frueh", "pjob@15:00"]
    # andere Schicht ersetzt nur die Schicht
    assert merge_entry(v, "spaet") == ["spaet", "pjob@15:00"]
    # derselbe Ort wird ersetzt, nicht verdoppelt
    assert merge_entry(v, "pjob@16:30") == ["frueh", "pjob@16:30"]


def test_merge_frei_and_remove():
    assert merge_entry(["frueh", "pjob@15:00"], "frei") == ["frei"]
    assert merge_entry(["frei"], "pjob@15:00") == ["pjob@15:00"]
    assert remove_entry(["frueh", "pjob@15:00"], "pjob") == ["frueh"]
    assert remove_entry(["frueh"], "frueh") == []


def test_two_events_one_day():
    from datetime import date
    from zoneinfo import ZoneInfo

    opts = {
        "shifts": [{"id": "frueh", "name": "Früh", "start": "05:30", "end": "13:30", "color": "#f59e0b"}],
        "places": [{"id": "pjob", "name": "Zweitjob", "end": "23:00", "color": "#22c55e"}],
    }
    days = {"2026-12-19": ["frueh", "pjob@16:00"]}
    evs = events_for_day(days, opts, date(2026, 12, 19), ZoneInfo("Europe/Berlin"))
    assert [e.name for e in evs] == ["Früh", "Zweitjob"]
    assert evs[1].start.hour == 16 and evs[1].end.hour == 23


def test_current_event():
    o = {
        "shifts": [FRUEH, NIGHT],
        "places": [{"id": "pj", "name": "Zweitjob", "end": "23:00", "color": "#22c55e"}],
    }
    days = {"2026-12-19": ["frueh", "pj@16:00"], "2026-12-18": ["nacht"]}
    cur = shifts.current_event
    assert cur(days, o, dt(2026, 12, 19, 10, 0), TZ).name == "Früh"
    assert cur(days, o, dt(2026, 12, 19, 14, 0), TZ) is None
    ev = cur(days, o, dt(2026, 12, 19, 18, 30), TZ)
    assert ev.name == "Zweitjob" and ev.end.hour == 23
    assert cur(days, o, dt(2026, 12, 19, 2, 0), TZ).name == "Nacht"  # Nachtschicht von gestern
    assert cur(days, o, dt(2026, 12, 19, 13, 30), TZ) is None  # Ende ist exklusiv


def test_custom_entry():
    v = shifts.custom_value("  Arzt   Termin ", "14:00", "15:30")
    assert v == "~14:00-15:30~Arzt Termin"
    assert shifts.parse_custom(v)[0] == "Arzt Termin"
    cur = shifts.merge_entry(shifts.merge_entry([], "frueh"), v)
    assert cur == ["frueh", v]
    # Schicht wechseln behält den eigenen Eintrag, Orte und eigene Einträge werden nach Zeit sortiert
    assert shifts.merge_entry(cur, "spaet") == ["spaet", v]
    assert shifts.merge_entry(cur, "pj@08:00") == ["frueh", "pj@08:00", v]
    assert shifts.remove_entry(cur, v) == ["frueh"]
    assert shifts.merge_entry(cur, "frei") == ["frei"]
    evs = shifts.events_for_day({"2026-12-19": cur}, opts(FRUEH), date(2026, 12, 19), TZ)
    assert [e.name for e in evs] == ["Früh", "Arzt Termin"]
    assert evs[1].start.hour == 14 and evs[1].end.minute == 30
    with pytest.raises(ValueError):
        shifts.custom_value("   ", "14:00", "15:00")


def test_urlaub():
    assert shifts.merge_entry(["frueh", "pj@16:00"], "urlaub") == ["urlaub"]
    assert shifts.merge_entry(["urlaub"], "frueh") == ["frueh"]
    assert shifts.merge_entry(["urlaub"], "pj@16:00") == ["pj@16:00"]
    assert shifts.merge_entry(["frei"], "urlaub") == ["urlaub"]
    assert "urlaub" in shifts.RESERVED
    evs = shifts.events_for_day({"2026-12-21": ["urlaub"]}, opts(FRUEH), date(2026, 12, 21), TZ)
    assert evs == []
