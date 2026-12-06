import copy
import datetime as dt

import pytest
import yaml

from calesc.data import DATA, load_all, load_gaps, parse_scope, validate_all, validate_scope


def raw(name):
    with open(DATA / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def errs_of(r):
    return validate_scope(parse_scope(r))


def test_real_data_is_valid():
    assert validate_all() == []


def test_scopes_loaded():
    ids = {s.id for s in load_all()}
    assert {"ES-MD", "ES-CT", "ES-CM-AB", "ES-CM-CR", "ES-CM-CU", "ES-CM-GU", "ES-CM-TO",
            "ES-VC", "ES-GA", "ES-ML", "ES-EX"} <= ids


def test_gaps_cover_the_rest_of_spain():
    covered = {s.subdivision for s in load_all()}
    pending = {g["id"] for g in load_gaps()}
    # 17 comunidades + Ceuta y Melilla
    assert len(covered | pending) == 19
    assert not covered & pending


# Fechas comprobadas a mano en el texto oficial (bloque 91).
@pytest.mark.parametrize("scope,typ,level,start,end", [
    ("ES-MD", "inicio", "infantil_primaria", "2026-09-07", "2026-09-07"),
    ("ES-MD", "inicio", "eso", "2026-09-08", "2026-09-08"),
    ("ES-MD", "fin", "eso", "2027-06-18", "2027-06-18"),
    ("ES-MD", "vacaciones", None, "2026-12-23", "2027-01-06"),
    ("ES-MD", "no_lectivo", None, "2027-01-07", "2027-01-08"),
    ("ES-CT", "vacaciones", None, "2026-12-22", "2027-01-07"),
    ("ES-CT", "fin", "bachillerato", "2027-06-17", "2027-06-17"),
    ("ES-CM-TO", "vacaciones", None, "2026-12-23", "2027-01-08"),
    ("ES-CM-CU", "no_lectivo", None, "2027-05-28", "2027-05-28"),
    # Bloque 92
    ("ES-VC", "inicio", "infantil_primaria", "2026-09-09", "2026-09-09"),
    ("ES-VC", "vacaciones", None, "2027-03-25", "2027-04-05"),
    ("ES-VC", "festivo", None, "2026-10-09", "2026-10-09"),
    ("ES-GA", "fin", "eso", "2027-06-21", "2027-06-21"),
    ("ES-GA", "vacaciones", None, "2027-02-08", "2027-02-10"),
    ("ES-GA", "no_lectivo", None, "2026-12-07", "2026-12-07"),
    ("ES-ML", "fin", "infantil_primaria", "2027-06-23", "2027-06-23"),
    ("ES-ML", "vacaciones", None, "2027-03-22", "2027-03-26"),
    ("ES-ML", "no_lectivo", None, "2027-03-29", "2027-04-02"),
    ("ES-EX", "inicio", "bachillerato", "2026-09-11", "2026-09-11"),
    ("ES-EX", "no_lectivo", None, "2027-01-29", "2027-01-29"),
    ("ES-EX", "vacaciones", None, "2026-12-23", "2027-01-07"),
    # Bloque 93
    ("ES-CN", "inicio", "eso", "2026-09-10", "2026-09-10"),
    ("ES-CN", "vacaciones", None, "2027-03-22", "2027-03-26"),
    ("ES-CN", "festivo", None, "2026-12-07", "2026-12-07"),
    ("ES-CL", "inicio", "eso", "2026-09-15", "2026-09-15"),
    ("ES-CL", "fin", "infantil_primaria", "2027-06-24", "2027-06-24"),
    ("ES-CL", "vacaciones", None, "2027-03-20", "2027-03-30"),
    ("ES-AS", "fin", "bachillerato", "2027-06-23", "2027-06-23"),
    ("ES-AS", "no_lectivo", None, "2026-11-03", "2026-11-04"),
    ("ES-AS", "vacaciones", None, "2026-12-23", "2027-01-10"),
])
def test_checked_dates(scope, typ, level, start, end):
    sc = next(s for s in load_all() if s.id == scope)
    hits = [e for e in sc.events if e.type == typ and (level is None or level in e.levels)
            and e.start == dt.date.fromisoformat(start)]
    assert hits and hits[0].end == dt.date.fromisoformat(end)


def test_madrid_back_to_school_after_christmas_is_monday_11():
    sc = next(s for s in load_all() if s.id == "ES-MD")
    off = set()
    for e in sc.events:
        if e.type in ("vacaciones", "no_lectivo", "festivo"):
            d = e.start
            while d <= e.end:
                off.add(d)
                d += dt.timedelta(days=1)
    d = dt.date(2027, 1, 1)
    while d in off or d.weekday() >= 5:
        d += dt.timedelta(days=1)
    assert d == dt.date(2027, 1, 11)


def test_clm_provinces_agree():
    clm = [s for s in load_all() if s.subdivision == "ES-CM"]
    assert len(clm) == 5
    sig = {tuple((e.type, e.start, e.end) for e in s.events) for s in clm}
    assert len(sig) == 1


def test_rejects_source_not_https():
    r = raw("ES-MD.yaml")
    r["sources"]["orden"]["url"] = "http://www.bocm.es/x.pdf"
    assert any("https" in e for e in errs_of(r))


def test_rejects_unofficial_domain():
    r = raw("ES-MD.yaml")
    r["sources"]["orden"]["url"] = "https://www.micole.net/calendario.pdf"
    assert any("dominio oficial" in e for e in errs_of(r))


def test_copy_requires_cve():
    r = raw("ES-CT.yaml")
    del r["sources"]["ordre"]["cve"]
    assert any("CVE" in e for e in errs_of(r))


def test_copy_on_unknown_domain_rejected():
    r = raw("ES-CT.yaml")
    r["sources"]["ordre"]["url"] = "https://blog.example.com/orden.pdf"
    assert any("copia" in e for e in errs_of(r))


def test_rejects_undeclared_source():
    r = raw("ES-MD.yaml")
    r["events"][0]["source"] = "prensa"
    assert any("no declarada" in e for e in errs_of(r))


def test_rejects_end_before_start():
    r = raw("ES-MD.yaml")
    ev = next(e for e in r["events"] if e["type"] == "vacaciones")
    ev["end"] = dt.date(2026, 12, 1)
    assert any("antes de empezar" in e for e in errs_of(r))


def test_rejects_outside_course():
    r = raw("ES-MD.yaml")
    r["events"].append({"type": "no_lectivo", "start": dt.date(2027, 9, 10), "name": "x", "source": "orden"})
    assert any("fuera del curso" in e for e in errs_of(r))


def test_rejects_missing_fin():
    r = raw("ES-CT.yaml")
    r["events"] = [e for e in r["events"] if not (e["type"] == "fin" and "eso" in e["levels"])]
    assert any("eso necesita" in e for e in errs_of(r))


def test_rejects_duplicate_inicio():
    r = raw("ES-CT.yaml")
    r["events"].append(copy.deepcopy(r["events"][0]))
    assert any("infantil_primaria necesita" in e for e in errs_of(r))


def test_rejects_overlap():
    r = raw("ES-MD.yaml")
    r["events"].append({"type": "no_lectivo", "start": dt.date(2026, 12, 30), "name": "x", "source": "orden"})
    assert any("solapan" in e for e in errs_of(r))


def test_rejects_holiday_outside_classes():
    r = raw("ES-CM-AB.yaml")
    r["events"].append({"type": "no_lectivo", "start": dt.date(2027, 6, 25), "name": "x", "source": "resolucion"})
    assert any("fuera de las clases" in e for e in errs_of(r))


def test_rejects_unknown_level_and_type():
    r = raw("ES-MD.yaml")
    r["events"][0]["levels"] = ["fp"]
    r["events"][1]["type"] = "puente"
    errs = errs_of(r)
    assert any("niveles desconocidos" in e for e in errs)
    assert any("tipo" in e for e in errs)


def test_every_source_has_hash():
    for sc in load_all():
        for s in sc.sources.values():
            assert len(s.get("sha256", "")) == 64


def test_back_to_school_after_easter():
    # Primer día lectivo tras Semana Santa / Pascua, comprobado en cada texto oficial.
    expected = {"ES-VC": dt.date(2027, 4, 6), "ES-ML": dt.date(2027, 4, 5),
                "ES-GA": dt.date(2027, 3, 30), "ES-EX": dt.date(2027, 3, 30), "ES-MD": dt.date(2027, 3, 30),
                "ES-CN": dt.date(2027, 3, 29), "ES-CB": dt.date(2027, 3, 29), "ES-CL": dt.date(2027, 3, 31), "ES-AS": dt.date(2027, 3, 29),
                "ES-IB": dt.date(2027, 4, 5)}
    for sc in load_all():
        if sc.id not in expected:
            continue
        off = set()
        for e in sc.events:
            if e.type in ("vacaciones", "no_lectivo", "festivo"):
                d = e.start
                while d <= e.end:
                    off.add(d)
                    d += dt.timedelta(days=1)
        d = dt.date(2027, 3, 25)  # dentro de las vacaciones en los cinco
        while d in off or d.weekday() >= 5:
            d += dt.timedelta(days=1)
        assert d == expected[sc.id], sc.id


def _ics_events(path):
    """Lee DTSTART/DTEND (fechas) y SUMMARY de un ICS sencillo, con líneas plegadas."""
    text = path.read_text(encoding="utf-8").replace("\r\n ", "").replace("\n ", "")
    out, cur = [], {}
    for line in text.splitlines():
        if line.startswith("BEGIN:VEVENT"):
            cur = {}
        elif line.startswith("DTSTART"):
            cur["start"] = dt.datetime.strptime(line.split(":")[-1][:8], "%Y%m%d").date()
        elif line.startswith("DTEND"):
            cur["end"] = dt.datetime.strptime(line.split(":")[-1][:8], "%Y%m%d").date() - dt.timedelta(days=1)
        elif line.startswith("SUMMARY"):
            cur["summary"] = line.split(":", 1)[1]
        elif line.startswith("END:VEVENT"):
            out.append(cur)
    return out


def test_cyl_matches_official_ics():
    # Todo periodo no lectivo nuestro de CyL aparece igual en el ICS de la Consejería.
    from pathlib import Path
    ics = _ics_events(Path(__file__).parent / "fixtures" / "cyl-oficial.ics")
    official = {(e["start"], e["end"]) for e in ics}
    days = {d for e in ics for d in [e["start"]]}
    cl = next(s for s in load_all() if s.id == "ES-CL")
    for e in cl.events:
        if e.type in ("vacaciones", "no_lectivo"):
            assert (e.start, e.end) in official, e.name
        elif e.type == "festivo":
            d = e.start
            while d <= e.end:
                assert d in days, (e.name, d)
                d += dt.timedelta(days=1)
        else:
            assert e.start in days, e.name


def test_datos_oficiales_needs_official_domain():
    r = raw("ES-CL.yaml")
    r["sources"]["ics"]["url"] = "https://calendarios.example.com/cyl.ics"
    assert any("dominio oficial" in e for e in errs_of(r))


def test_basque_country_is_a_gap_with_reason():
    pv = next(g for g in load_gaps() if g["id"] == "ES-PV")
    assert "centro" in pv["reason"]


def test_cantabria_november_week_and_copy():
    cb = next(s for s in load_all() if s.id == "ES-CB")
    assert cb.sources["orden"]["cve"] == "CVE-2026-3151"
    nov = [e for e in cb.events if e.start == dt.date(2026, 11, 2)]
    assert nov and nov[0].end == dt.date(2026, 11, 6)
    fins = {lv: e.start for e in cb.events if e.type == "fin" for lv in e.levels}
    assert fins == {"infantil_primaria": dt.date(2027, 6, 23), "eso": dt.date(2027, 6, 24),
                    "bachillerato": dt.date(2027, 6, 24)}


def test_balears_same_dates_all_levels_and_amendment():
    ib = next(s for s in load_all() if s.id == "ES-IB")
    starts = {lv: e.start for e in ib.events if e.type == "inicio" for lv in e.levels}
    fins = {lv: e.start for e in ib.events if e.type == "fin" for lv in e.levels}
    assert set(starts.values()) == {dt.date(2026, 9, 10)} and len(starts) == 3
    assert set(fins.values()) == {dt.date(2027, 6, 18)} and len(fins) == 3
    # La modificación del BOIB 82 no cambia fechas, pero queda como fuente.
    assert set(ib.sources) == {"resolucion", "modificacion"}
    assert any(e.start == dt.date(2027, 2, 26) and e.type == "no_lectivo" for e in ib.events)


def test_balears_lective_days_match_176_plus_center_days():
    # 176 días lectivos oficiales (cuarto.4) + 2 fiestas locales + 2 de libre disposición (séptimo.2 y .4),
    # que fija cada centro y no se exportan.
    ib = next(s for s in load_all() if s.id == "ES-IB")
    off = set()
    for e in ib.events:
        if e.type in ("vacaciones", "no_lectivo", "festivo"):
            d = e.start
            while d <= e.end:
                off.add(d)
                d += dt.timedelta(days=1)
    d, n = dt.date(2026, 9, 10), 0
    while d <= dt.date(2027, 6, 18):
        n += d.weekday() < 5 and d not in off
        d += dt.timedelta(days=1)
    assert n == 176 + 4


def test_aragon_provincial_days_differ():
    # BOA 88 (12-05-2025), decimosexto.4: lo único que cambia entre provincias.
    prov = {s.id: {e.start for e in s.events if e.name.startswith("Vacaciones provinciales")}
            for s in load_all() if s.id.startswith("ES-AR-")}
    assert prov == {
        "ES-AR-HU": {dt.date(2027, 2, 18), dt.date(2027, 5, 3)},
        "ES-AR-TE": {dt.date(2027, 2, 18), dt.date(2027, 4, 26)},
        "ES-AR-Z": {dt.date(2026, 10, 13), dt.date(2027, 5, 3)},
    }
    for s in load_all():
        if s.id.startswith("ES-AR-"):
            starts = {lv: e.start for e in s.events if e.type == "inicio" for lv in e.levels}
            assert starts == {"infantil_primaria": dt.date(2026, 9, 8), "eso": dt.date(2026, 9, 8),
                              "bachillerato": dt.date(2026, 9, 9)}


def test_ceuta_from_colour_calendar():
    # Leído con tools/colorcal.py del PDF de la Dirección Provincial (12-06-2026).
    ce = next(s for s in load_all() if s.id == "ES-CE")
    starts = {e.start for e in ce.events if e.type == "inicio"}
    assert starts == {dt.date(2026, 9, 8)}
    off = {(e.type, e.start, e.end) for e in ce.events}
    assert ("vacaciones", dt.date(2026, 12, 23), dt.date(2027, 1, 7)) in off
    assert ("no_lectivo", dt.date(2027, 3, 29), dt.date(2027, 4, 2)) in off
    # Mismo Ministerio que Melilla: la Navidad y la Semana Santa coinciden.
    ml = next(s for s in load_all() if s.id == "ES-ML")
    vac = lambda s: {(e.start, e.end) for e in s.events if e.type == "vacaciones"}
    assert vac(ce) == vac(ml)
