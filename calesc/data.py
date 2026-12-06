"""Carga y validación de `data/*.yaml`.

Reglas (cada una tiene su test):
- cada evento cita una fuente declarada en el archivo;
- cada fuente es https, de un dominio oficial y trae fecha de publicación;
  una `copia_oficial` (PDF del boletín alojado en otra web pública) exige además el CVE;
  `datos_oficiales` (ICS o dataset de la consejería) solo vale desde un dominio oficial;
- las fechas caen dentro del curso (1-09 a 31-08) y `end` >= `start`;
- cada nivel tiene exactamente un inicio y un fin, y el inicio va antes del fin;
- vacaciones, festivos y no lectivos caen entre el primer inicio y el último fin;
- dos periodos del mismo ámbito no se solapan.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

LEVELS = ("infantil_primaria", "eso", "bachillerato")
TYPES = ("inicio", "fin", "vacaciones", "festivo", "no_lectivo")
PERIOD_TYPES = ("vacaciones", "festivo", "no_lectivo")
KINDS = ("boletin", "resolucion", "copia_oficial", "datos_oficiales")

# Dominios de boletines y consejerías. Una web municipal solo vale como `copia_oficial` con CVE.
OFFICIAL_DOMAINS = (
    "bocm.es",
    "dogc.gencat.cat",
    "gencat.cat",
    "castillalamancha.es",
    "docm.jccm.es",
    "dogv.gva.es",
    "gva.es",
    "xunta.gal",
    "boe.es",
    "juntadeandalucia.es",
    "asturias.es",
    "jcyl.es",
    "educacionfpydeportes.gob.es",
    "juntaex.es",
    "gobiernodecanarias.org",
    "caib.es",
    "euskadi.eus",
    "aragon.es",
)
# laboral-social.com: copia del PDF original del BOC de Cantabria (boc.cantabria.es no responde a la caja).
COPY_DOMAINS = ("paeria.cat", "alicante.es", "coruna.gal", "laboral-social.com")


class ValidationError(Exception):
    pass


@dataclass
class Event:
    type: str
    start: dt.date
    end: dt.date
    name: str
    source: str
    levels: tuple[str, ...]
    ref: str | None = None


@dataclass
class Scope:
    id: str
    name: str
    subdivision: str
    course: str
    sources: dict
    events: list[Event]
    province: str | None = None
    notes: list[str] = field(default_factory=list)
    path: Path | None = None

    @property
    def course_bounds(self) -> tuple[dt.date, dt.date]:
        y = int(self.course.split("-")[0])
        return dt.date(y, 9, 1), dt.date(y + 1, 8, 31)


def _date(v, where):
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError as e:
        raise ValidationError(f"{where}: fecha no válida {v!r}") from e


def _domain_ok(host: str, domains) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def check_source(key: str, s: dict, where: str) -> list[str]:
    errs = []
    url = s.get("url", "")
    p = urlparse(url)
    if p.scheme != "https":
        errs.append(f"{where}: la fuente {key} no es https")
    kind = s.get("kind")
    if kind not in KINDS:
        errs.append(f"{where}: la fuente {key} tiene kind {kind!r}")
    host = p.hostname or ""
    if kind == "copia_oficial":
        if not s.get("cve"):
            errs.append(f"{where}: la copia {key} no trae CVE")
        if not (_domain_ok(host, OFFICIAL_DOMAINS) or _domain_ok(host, COPY_DOMAINS)):
            errs.append(f"{where}: dominio no admitido para copia: {host}")
    elif not _domain_ok(host, OFFICIAL_DOMAINS):
        errs.append(f"{where}: la fuente {key} no es de un dominio oficial ({host})")
    if not s.get("published"):
        errs.append(f"{where}: la fuente {key} no tiene fecha de publicación")
    if not s.get("title"):
        errs.append(f"{where}: la fuente {key} no tiene título")
    return errs


def parse_scope(raw: dict, path: Path | None = None) -> Scope:
    where = str(path.name if path else raw.get("id", "?"))
    for k in ("id", "name", "subdivision", "course", "sources", "events"):
        if k not in raw:
            raise ValidationError(f"{where}: falta {k}")
    events = []
    for i, e in enumerate(raw["events"]):
        w = f"{where} evento {i}"
        start = _date(e.get("start"), w)
        end = _date(e.get("end", start), w)
        levels = tuple(e.get("levels") or LEVELS)
        events.append(Event(type=e.get("type"), start=start, end=end, name=e.get("name", ""),
                            source=e.get("source"), levels=levels, ref=e.get("ref")))
    return Scope(id=raw["id"], name=raw["name"], subdivision=raw["subdivision"], course=str(raw["course"]),
                 sources=raw["sources"], events=events, province=raw.get("province"),
                 notes=raw.get("notes", []), path=path)


def validate_scope(sc: Scope) -> list[str]:
    where = sc.path.name if sc.path else sc.id
    errs = []
    if not sc.sources:
        errs.append(f"{where}: sin fuentes")
    for k, s in sc.sources.items():
        errs += check_source(k, s, where)
    lo, hi = sc.course_bounds
    for i, e in enumerate(sc.events):
        w = f"{where} evento {i} ({e.name})"
        if e.type not in TYPES:
            errs.append(f"{w}: tipo {e.type!r}")
        if e.source not in sc.sources:
            errs.append(f"{w}: fuente {e.source!r} no declarada")
        if e.end < e.start:
            errs.append(f"{w}: termina antes de empezar")
        if e.start < lo or e.end > hi:
            errs.append(f"{w}: fuera del curso {sc.course}")
        bad = [lv for lv in e.levels if lv not in LEVELS]
        if bad:
            errs.append(f"{w}: niveles desconocidos {bad}")
        if e.type in ("inicio", "fin") and e.end != e.start:
            errs.append(f"{w}: {e.type} debe ser un solo día")
        if not e.name:
            errs.append(f"{w}: sin nombre")
    # inicio y fin por nivel
    starts, ends = {}, {}
    for e in sc.events:
        for lv in e.levels:
            if e.type == "inicio":
                starts.setdefault(lv, []).append(e.start)
            elif e.type == "fin":
                ends.setdefault(lv, []).append(e.start)
    for lv in LEVELS:
        s, f = starts.get(lv, []), ends.get(lv, [])
        if len(s) != 1 or len(f) != 1:
            errs.append(f"{where}: {lv} necesita un inicio y un fin (tiene {len(s)} y {len(f)})")
        elif s[0] >= f[0]:
            errs.append(f"{where}: {lv} empieza después de acabar")
    if starts and ends:
        first = min(min(v) for v in starts.values())
        last = max(max(v) for v in ends.values())
        for e in sc.events:
            if e.type in PERIOD_TYPES and (e.start <= first or e.end >= last):
                errs.append(f"{where}: {e.name} ({e.start}) cae fuera de las clases")
    periods = sorted((e for e in sc.events if e.type in PERIOD_TYPES), key=lambda e: e.start)
    for a, b in zip(periods, periods[1:]):
        if b.start <= a.end and set(a.levels) & set(b.levels):
            errs.append(f"{where}: se solapan {a.name} ({a.start}) y {b.name} ({b.start})")
    return errs


def load_all(data_dir: Path = DATA) -> list[Scope]:
    scopes = []
    for p in sorted(data_dir.glob("ES-*.yaml")):
        with open(p, encoding="utf-8") as f:
            scopes.append(parse_scope(yaml.safe_load(f), p))
    return scopes


def load_gaps(data_dir: Path = DATA) -> list[dict]:
    with open(data_dir / "gaps.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or []


def validate_all(data_dir: Path = DATA) -> list[str]:
    errs = []
    scopes = load_all(data_dir)
    ids = [s.id for s in scopes]
    if len(ids) != len(set(ids)):
        errs.append("ids repetidos")
    for sc in scopes:
        if sc.path and sc.path.stem != sc.id:
            errs.append(f"{sc.path.name}: el id {sc.id} no coincide con el nombre del archivo")
        errs += validate_scope(sc)
    covered = {s.subdivision for s in scopes}
    for g in load_gaps(data_dir):
        if g["id"] in covered:
            errs.append(f"gaps.yaml: {g['id']} ya tiene datos")
    return errs
