"""Exportadores: ICS (uno por ámbito y uno por ámbito y nivel), JSON y CSV al estilo OpenHolidays.

Todo es determinista: con los mismos YAML sale el mismo byte a byte (DTSTAMP sale de la fuente más
reciente del ámbito, no del reloj), para que el diff de `dist/` solo cambie cuando cambian los datos.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import uuid
from pathlib import Path

from .data import LEVELS, Event, Scope, load_all, load_gaps

PRODID = "-//calendario-escolar-es//ES"
UID_DOMAIN = "calendario-escolar-es"
SITE = "https://jesusborobia3.github.io/calendario-escolar-es/"
UUID_NS = uuid.uuid5(uuid.NAMESPACE_URL, SITE)

LEVEL_NAMES = {
    "infantil_primaria": "Infantil y primaria",
    "eso": "ESO",
    "bachillerato": "Bachillerato",
}
DISCLAIMER = ("Sin fiestas locales ni días de libre disposición de cada centro. "
              "Manda el calendario de tu centro.")

OH_HEADER = ["Id", "Country", "StartDate", "EndDate", "Type", "RegionalScope", "Name", "Subdivisions"]
# Nombres genéricos que OpenHolidays ya usa en sus CSV de España (mismas cadenas).
OH_NAMES = {
    "navidad": "ES Vacaciones de Navidad,CA Vacances de Nadal,DE Weihnachtsferien,EN Christmas holidays",
    "semana_santa": "ES Vacaciones de Semana Santa,CA Vacances de Setmana Santa,DE Osterferien,EN Easter holidays",
    "pascua": "ES Vacaciones de Pascua,CA Vacances de Pasqua,DE Osterferien,EN Easter holidays",
    "no_lectivo": "ES Día no lectivo,CA Dia no lectiu,DE Schulfreier Tag,EN Non-teaching day",
    "no_lectivos": "ES Días no lectivos,CA Dies no lectius,DE Schulfreie Tage,EN Non-teaching days",
    "fin": "ES Fin de lecciones,CA Final de lliçons,DE Unterrichtsende,EN End of lessons",
}


# ---------- utilidades ----------

def level_label(levels) -> str:
    levels = [lv for lv in LEVELS if lv in levels]
    if len(levels) == len(LEVELS):
        return ""
    names = [LEVEL_NAMES[lv] for lv in levels]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " y " + names[-1].lower()


def event_uid(sc: Scope, e: Event, level: str | None = None) -> str:
    key = "|".join([sc.id, level or "*", e.type, e.start.isoformat(), e.end.isoformat(),
                    ",".join(e.levels), e.name])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:20] + "@" + UID_DOMAIN


def scope_stamp(sc: Scope) -> str:
    pub = max(dt.date.fromisoformat(str(s["published"])) for s in sc.sources.values())
    return pub.strftime("%Y%m%dT000000Z")


def ics_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line: str) -> str:
    """Pliega a 75 octetos (RFC 5545 3.1) sin partir caracteres UTF-8."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        limit = 75 if not out else 74  # las continuaciones llevan un espacio delante
        if size + n > limit:
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return "\r\n ".join(out)


def _source_text(sc: Scope, e: Event) -> str:
    s = sc.sources[e.source]
    ref = f", apartado {e.ref}" if e.ref else ""
    cve = f" ({s['cve']})" if s.get("cve") else ""
    return f"Fuente: {s['title']}{cve}{ref}. {s['url']}"


# ---------- ICS ----------

def events_for(sc: Scope, level: str | None):
    evs = [e for e in sc.events if level is None or level in e.levels]
    return sorted(evs, key=lambda e: (e.start, e.end, e.type, e.name))


def to_ics(sc: Scope, level: str | None = None) -> str:
    title = f"Calendario escolar {sc.course} · {sc.name}"
    if level:
        title += f" ({LEVEL_NAMES[level]})"
    stamp = scope_stamp(sc)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_escape(title)}",
        f"X-WR-CALDESC:{ics_escape(DISCLAIMER)}",
        "X-WR-TIMEZONE:Europe/Madrid",
        "REFRESH-INTERVAL;VALUE=DURATION:P1D",
        "X-PUBLISHED-TTL:P1D",
    ]
    for e in events_for(sc, level):
        summary = e.name
        if level is None:
            lab = level_label(e.levels)
            if lab:
                summary += f" ({lab})"
        desc = _source_text(sc, e) + "\n" + DISCLAIMER
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event_uid(sc, e, level)}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{e.start:%Y%m%d}",
            f"DTEND;VALUE=DATE:{e.end + dt.timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{ics_escape(summary)}",
            f"DESCRIPTION:{ics_escape(desc)}",
            f"URL:{sc.sources[e.source]['url']}",
            f"CATEGORIES:{e.type.upper()}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(fold(l) + "\r\n" for l in lines)


# ---------- JSON ----------

def to_json(scopes: list[Scope], gaps: list[dict]) -> str:
    doc = {
        "course": scopes[0].course if scopes else None,
        "site": SITE,
        "disclaimer": DISCLAIMER,
        "levels": LEVEL_NAMES,
        "scopes": [],
        "gaps": gaps,
    }
    for sc in scopes:
        doc["scopes"].append({
            "id": sc.id,
            "name": sc.name,
            "subdivision": sc.subdivision,
            "province": sc.province,
            "openholidays": oh_code(sc),
            "notes": sc.notes,
            "sources": {k: {kk: (str(vv) if isinstance(vv, dt.date) else vv) for kk, vv in s.items()}
                        for k, s in sc.sources.items()},
            "ics": f"ics/{sc.id}.ics",
            "ics_by_level": {lv: f"ics/{sc.id}/{lv}.ics" for lv in LEVELS},
            "events": [{
                "uid": event_uid(sc, e),
                "type": e.type,
                "start": e.start.isoformat(),
                "end": e.end.isoformat(),
                "name": e.name,
                "levels": list(e.levels),
                "source": e.source,
                "ref": e.ref,
            } for e in events_for(sc, None)],
        })
    return json.dumps(doc, ensure_ascii=False, indent=1, default=str) + "\n"


# ---------- CSV OpenHolidays ----------

def _oh_table() -> list[dict]:
    path = Path(__file__).with_name("oh_subdivisions.csv")
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def oh_code(sc: Scope) -> str:
    """Código corto de OpenHolidays (`MD`, `CM-AB`, `AR-ZG`…) del ámbito."""
    rows = _oh_table()
    if sc.province:
        for r in rows:
            if r["IsoCode"] == sc.province and r["Code"].startswith(sc.subdivision + "-"):
                return r["ShortName"]
        raise KeyError(f"{sc.id}: provincia {sc.province} sin código en OpenHolidays")
    for r in rows:
        if r["Code"] == sc.subdivision:
            return r["ShortName"]
    raise KeyError(f"{sc.id}: {sc.subdivision} sin código en OpenHolidays")


def _oh_name(e: Event) -> str:
    n = e.name.lower()
    if e.type == "fin":
        return OH_NAMES["fin"]
    if e.type == "vacaciones":
        if e.start.month in (12, 1):
            return OH_NAMES["navidad"]
        if "pascua" in n:
            return OH_NAMES["pascua"]
        if "semana santa" in n:
            return OH_NAMES["semana_santa"]
    if e.type == "no_lectivo" and n in ("día no lectivo", "días no lectivos"):
        return OH_NAMES["no_lectivo" if e.start == e.end else "no_lectivos"]
    return "ES " + e.name.replace(",", "").replace(";", "")


OH_LEVEL = "infantil_primaria"


def _oh_events(sc: Scope):
    """(fecha inicio, fecha fin o '', tipo, nombre, evento) en la vista de infantil y primaria.

    OpenHolidays no separa niveles en España. Los festivos se dejan fuera: OpenHolidays los tiene en
    `holidays.public.csv`. El verano tampoco va: depende del inicio del curso siguiente.
    """
    out = []
    for e in events_for(sc, OH_LEVEL):
        if e.type == "fin":
            typ, end = "EndOfLessons", ""
        elif e.type in ("vacaciones", "no_lectivo"):
            typ, end = "School", ("" if e.end == e.start else e.end.isoformat())
        else:
            continue
        out.append((e.start.isoformat(), end, typ, _oh_name(e), e))
    return out


def _provinces_of(subdivision: str) -> set[str]:
    return {r["IsoCode"] for r in _oh_table() if r["Code"].startswith(subdivision + "-")}


def oh_rows(scopes: list[Scope]) -> list[list[str]]:
    """Filas del CSV. Si todas las provincias de una comunidad están y comparten un periodo,
    sale una sola fila `Regional` con el código de la comunidad; lo demás, `Local` por provincia."""
    rows = []
    by_sub: dict[str, list[Scope]] = {}
    for sc in scopes:
        by_sub.setdefault(sc.subdivision, []).append(sc)
    for sub, group in by_sub.items():
        provincial = all(sc.province for sc in group)
        complete = provincial and {sc.province for sc in group} == _provinces_of(sub)
        if provincial and len(group) > 1 and complete:
            keys = [{k[:4] for k in _oh_events(sc)} for sc in group]
            common = set.intersection(*keys)
            sub_code = oh_code_of(sub)
            for k in sorted(common):
                rid = str(uuid.uuid5(UUID_NS, f"{sub}|{'|'.join(k)}"))
                rows.append([rid, "ES", k[0], k[1], k[2], "Regional", k[3], sub_code])
        else:
            common = set()
        for sc in group:
            code = oh_code(sc)
            for k in _oh_events(sc):
                if k[:4] in common:
                    continue
                scope_kind = "Local" if sc.province else "Regional"
                rid = str(uuid.uuid5(UUID_NS, event_uid(sc, k[4], "openholidays")))
                rows.append([rid, "ES", k[0], k[1], k[2], scope_kind, k[3], code])
    return rows


def oh_code_of(subdivision: str) -> str:
    for r in _oh_table():
        if r["Code"] == subdivision:
            return r["ShortName"]
    raise KeyError(subdivision)


def to_oh_csv(scopes: list[Scope]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(OH_HEADER)
    for r in oh_rows(scopes):
        w.writerow(r)
    return "\ufeff" + buf.getvalue()


# ---------- build ----------

def build(out: Path, scopes: list[Scope] | None = None, gaps: list[dict] | None = None) -> list[Path]:
    scopes = scopes if scopes is not None else load_all()
    gaps = gaps if gaps is not None else load_gaps()
    written = []

    def put(rel: str, text: str):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="")
        written.append(p)

    for sc in scopes:
        put(f"ics/{sc.id}.ics", to_ics(sc))
        for lv in LEVELS:
            put(f"ics/{sc.id}/{lv}.ics", to_ics(sc, lv))
    put(f"calendario-escolar-{scopes[0].course}.json", to_json(scopes, gaps))
    put(f"openholidays/holidays.school.{scopes[0].course}.csv", to_oh_csv(scopes))
    return written
