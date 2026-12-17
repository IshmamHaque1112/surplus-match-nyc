from datetime import date

from surplus_match.schedule import parse_schedule, status_on

SAT1, SAT2, SAT4 = date(2026, 12, 5), date(2026, 12, 12), date(2026, 12, 26)
WED, THU, TUE = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 15)


def test_weeks_of_month():
    s = parse_schedule("SAT (1,3)", "2-4PM")
    assert status_on(s, SAT1) == "Scheduled today" and status_on(s, SAT2) == "Not scheduled today"
    s = parse_schedule("SAT (4TH ONLY)", "10AM-12PM")
    assert status_on(s, SAT4) == "Scheduled today" and status_on(s, SAT1) == "Not scheduled today"
    assert status_on(parse_schedule("SAT (2,LAST)", "9-10AM"), SAT4) == "Scheduled today"


def test_single_letters_ranges_and_groups():
    s = parse_schedule("M,TUE,W,F", "10-11:30A&12:30-1:30P")
    assert status_on(s, WED) == "Scheduled today" and status_on(s, THU) == "Not scheduled today"
    assert s["rules"][0]["hours"] == [["10:00", "11:30"], ["12:30", "13:30"]]
    s = parse_schedule("MON-THUR/FRI", "1-5PM/2-5PM")
    assert len(s["rules"]) == 5 and s["rules"][4]["hours"] == [["14:00", "17:00"]]


def test_missing_am_pm_is_worked_out():
    assert parse_schedule("SAT", "9-12PM")["rules"][0]["hours"] == [["09:00", "12:00"]]
    assert parse_schedule("SAT", "12-2PM")["rules"][0]["hours"] == [["12:00", "14:00"]]


def test_appointment_only():
    s = parse_schedule("M,TUE,W/THU/F,SUN", "10A-3:3P/10A-5P/APPT ONLY")
    assert status_on(s, date(2026, 12, 18)) == "By appointment"
    assert status_on(s, THU) == "Scheduled today"


def test_unreadable_text_is_never_guessed():
    for days in ("SAT4)", "SUN (,4)"):
        s = parse_schedule(days, "10-11AM")
        assert not s["complete"] and status_on(s, SAT4) == "Check schedule"
    for hours in ("9AM-2PP", "10A-3:3P", "12:30-4:30"):
        assert parse_schedule("TUE", hours)["rules"][0]["hours"] is None
