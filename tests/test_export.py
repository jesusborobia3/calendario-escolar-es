import csv
import datetime as dt
import io
import json
from pathlib import Path

import icalendar
import pytest

from calesc.data import LEVELS, load_all, load_gaps
from calesc.export import (DISCLAIMER, OH_HEADER, build, event_uid, fold, ics_escape, level_label,
                           oh_code, oh_rows, to_ics, to_json, to_oh_csv)

FIX = Path(__file__).parent / "fixtures"
SCOPES = load_all()


def scope(i):
    return next(s for s in SCOPES if s.id == i)


def parsed(text):
    return icalendar.Calendar.from_ical(text)


def vevents(text):
    return [c for c in parsed(text).walk("VEVENT")]


# ---------- ICS ----------

@pytest.mark.parametrize("sc", SCOPES, ids=lambda s: s.id)
def test_ics_parses_and_has_every_event(sc):
    evs = vevents(to_ics(sc))
    assert len(evs) == len(sc.events)
    for lv in LEVELS:
        assert len(vevents(to_ics(sc, lv))) == sum(1 for e in sc.events if lv in e.levels)


@pytest.mark.parametrize("sc", SCOPES, ids=lambda s: s.id)
def test_ics_lines_are_crlf_and_at_most_75_octets(sc):
    text = to_ics(sc, "eso")
    assert text.endswith("\r\n")
    assert "\n" not in text.replace("\r\n", "")
    for line in text.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line


def test_fold_does_not_split_utf8_and_roundtrips():
    line = "SUMMARY:" + "ñá€" * 60
    folded = fold(line)
    for part in folded.split("\r\n"):
        part.encode("utf-8")  # sin caracteres partidos
        assert len(part.encode("utf-8")) <= 75
    assert folded.replace("\r\n ", "") == line


def test_escape():
    assert ics_escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"


def test_all_day_dtend_is_exclusive():
    md = vevents(to_ics(scope("ES-MD")))
    xmas = next(e for e in md if str(e["SUMMARY"]) == "Vacaciones de Navidad")
    assert xmas["DTSTART"].dt == dt.date(2026, 12, 23)
    assert xmas["DTEND"].dt == dt.date(2027, 1, 7)


def test_level_filter_madrid_start_dates():
    prim = vevents(to_ics(scope("ES-MD"), "infantil_primaria"))
    eso = vevents(to_ics(scope("ES-MD"), "eso"))
    start = lambda evs: [e["DTSTART"].dt for e in evs if str(e["SUMMARY"]).startswith("Inicio")]
    assert start(prim) == [dt.date(2026, 9, 7)]
    assert start(eso) == [dt.date(2026, 9, 8)]


def test_combined_calendar_labels_level_specific_events():
    md = [str(e["SUMMARY"]) for e in vevents(to_ics(scope("ES-MD")))]
    assert "Inicio de las clases (Infantil y primaria)" in md
    assert "Inicio de las clases (ESO y bachillerato)" in md
    assert "Vacaciones de Navidad" in md


def test_level_label():
    assert level_label(LEVELS) == ""
    assert level_label(["eso"]) == "ESO"
    assert level_label(["bachillerato", "eso"]) == "ESO y bachillerato"


def test_uids_unique_and_stable():
    seen = set()
    for sc in SCOPES:
        for lv in (None,) + LEVELS:
            uids = [str(e["UID"]) for e in vevents(to_ics(sc, lv))]
            assert len(uids) == len(set(uids))
            assert not (set(uids) & seen), sc.id
            seen |= set(uids)
    sc = scope("ES-CT")
    assert to_ics(sc) == to_ics(load_all()[[s.id for s in SCOPES].index("ES-CT")])


def test_uid_changes_if_the_date_changes():
    sc = scope("ES-MD")
    e = sc.events[0]
    moved = type(e)(**{**e.__dict__, "start": e.start + dt.timedelta(days=1),
                       "end": e.end + dt.timedelta(days=1)})
    assert event_uid(sc, e) != event_uid(sc, moved)


def test_description_cites_source_and_disclaimer():
    ev = vevents(to_ics(scope("ES-CT")))[0]
    desc = str(ev["DESCRIPTION"])
    assert "CVE-DOGC-A-26113047-2026" in desc
    assert DISCLAIMER in desc
    assert str(ev["URL"]).startswith("https://")


def test_dtstamp_is_deterministic_from_sources():
    ev = vevents(to_ics(scope("ES-MD")))[0]
    assert ev["DTSTAMP"].dt == dt.datetime(2026, 6, 4, tzinfo=dt.timezone.utc)


def _official(path):
    out = set()
    for e in vevents(path.read_bytes()):
        s = e["DTSTART"].dt
        en = e["DTEND"].dt - dt.timedelta(days=1) if "DTEND" in e else s
        out.add((s, en))
    return out


def test_cyl_export_matches_official_ics():
    # Los periodos no lectivos de nuestro ICS de CyL están, con las mismas fechas, en el de la Consejería.
    official = _official(FIX / "cyl-oficial.ics")
    for e in vevents(to_ics(scope("ES-CL"))):
        if str(e["CATEGORIES"].cats[0]) in ("VACACIONES", "NO_LECTIVO"):
            span = (e["DTSTART"].dt, e["DTEND"].dt - dt.timedelta(days=1))
            assert span in official, str(e["SUMMARY"])


# ---------- JSON ----------

def test_json_structure():
    doc = json.loads(to_json(SCOPES, load_gaps()))
    assert doc["course"] == "2026-2027"
    assert len(doc["scopes"]) == len(SCOPES)
    assert {g["id"] for g in doc["gaps"]} == {g["id"] for g in load_gaps()}
    md = next(s for s in doc["scopes"] if s["id"] == "ES-MD")
    assert md["openholidays"] == "MD"
    assert md["sources"]["orden"]["published"] == "2026-06-04"
    assert md["ics_by_level"]["eso"] == "ics/ES-MD/eso.ics"
    assert all(e["source"] in md["sources"] for e in md["events"])


# ---------- CSV OpenHolidays ----------

def test_oh_codes():
    assert oh_code(scope("ES-AR-Z")) == "AR-ZG"
    assert oh_code(scope("ES-CM-AB")) == "CM-AB"
    assert oh_code(scope("ES-MD")) == "MD"
    for sc in SCOPES:
        oh_code(sc)  # ninguno falla


def _csv_rows():
    text = to_oh_csv(SCOPES)
    assert text.startswith("﻿")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=";"))


def test_oh_csv_header_and_shape():
    rows = _csv_rows()
    assert rows[0] == OH_HEADER
    ids = [r[0] for r in rows[1:]]
    assert len(ids) == len(set(ids))
    for r in rows[1:]:
        assert len(r) == 8 and r[1] == "ES"
        assert r[4] in ("School", "EndOfLessons")
        assert r[5] in ("Regional", "Local")
        start = dt.date.fromisoformat(r[2])
        if r[3]:
            assert dt.date.fromisoformat(r[3]) > start
        assert r[6].startswith("ES ")


def test_oh_one_end_of_lessons_per_region_or_province():
    rows = _csv_rows()[1:]
    ends = [r[7] for r in rows if r[4] == "EndOfLessons"]
    assert len(ends) == len(set(ends))
    # Aragón y CLM tienen todas sus provincias y el mismo fin: una sola fila regional.
    assert "AR" in ends and "CM" in ends
    assert not any(c.startswith(("AR-", "CM-")) for c in ends)


def test_oh_provincial_days_stay_local():
    rows = _csv_rows()[1:]
    pilar = [r for r in rows if r[2] == "2026-10-13"]
    assert [(r[5], r[7]) for r in pilar] == [("Local", "AR-ZG")]


def test_oh_leaves_out_public_holidays():
    rows = _csv_rows()[1:]
    assert not any(r[2] == "2026-10-12" for r in rows)


def test_oh_rows_deterministic():
    assert oh_rows(SCOPES) == oh_rows(load_all())


# ---------- build ----------

def test_build_writes_everything(tmp_path):
    files = build(tmp_path)
    assert len(files) == len(SCOPES) * (1 + len(LEVELS)) + 2
    assert (tmp_path / "ics" / "ES-GA" / "bachillerato.ics").exists()
    first = {p: p.read_bytes() for p in files}
    build(tmp_path)
    assert first == {p: p.read_bytes() for p in files}
