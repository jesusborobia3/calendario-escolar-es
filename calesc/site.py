"""Web estática: `python -m calesc site _site`.

Escribe los ICS, el JSON y el CSV de `export.build` y, encima, `index.html` con una ficha por ámbito:
inicio y fin por nivel, vacaciones, festivos y días no lectivos, botones para suscribirse
(`webcal://`, Google Calendar y descarga) y la norma con su enlace. Todo sale en el HTML, sin JS
obligatorio; `app.js` solo filtra por ámbito y nivel y marca lo que ya ha pasado.
"""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from urllib.parse import quote

from .data import LEVELS, Scope, load_all, load_gaps
from .export import DISCLAIMER, LEVEL_NAMES, SITE, build, events_for

REPO = "https://github.com/jesusborobia3/calendario-escolar-es"
TYPE_NAMES = {
    "inicio": "Inicio",
    "fin": "Fin",
    "vacaciones": "Vacaciones",
    "festivo": "Festivo",
    "no_lectivo": "No lectivo",
}
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")

e = html.escape


def fmt(d: dt.date) -> str:
    return f"{WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def fmt_range(a: dt.date, b: dt.date) -> str:
    return fmt(a) if a == b else f"{fmt(a)} – {fmt(b)}"


def webcal(rel: str) -> str:
    return "webcal://" + SITE.removeprefix("https://") + rel


def gcal(rel: str) -> str:
    return "https://calendar.google.com/calendar/r?cid=" + quote(webcal(rel), safe="")


def subscribe_links(rel: str, label: str) -> str:
    return (f'<span class="sub">{e(label)}: '
            f'<a href="{e(webcal(rel))}">webcal</a> · '
            f'<a href="{e(gcal(rel))}" rel="noopener">Google</a> · '
            f'<a href="{e(rel)}" download>.ics</a></span>')


def levels_attr(levels) -> str:
    return " ".join(levels)


def scope_card(sc: Scope) -> str:
    out = [f'<section class="scope" id="{e(sc.id)}" data-id="{e(sc.id)}">',
           f'<h2>{e(sc.name)} <a class="anchor" href="#{e(sc.id)}">#</a></h2>']
    starts = {lv: ev.start for ev in sc.events if ev.type == "inicio" for lv in ev.levels}
    ends = {lv: ev.start for ev in sc.events if ev.type == "fin" for lv in ev.levels}
    out.append('<table class="course"><thead><tr><th>Nivel</th><th>Empieza</th><th>Acaba</th>'
               '<th>Suscribirse</th></tr></thead><tbody>')
    for lv in LEVELS:
        a, b = starts.get(lv), ends.get(lv)
        out.append(f'<tr data-levels="{lv}"><td>{e(LEVEL_NAMES[lv])}</td>'
                   f'<td>{fmt(a) if a else "—"}</td><td>{fmt(b) if b else "—"}</td>'
                   f'<td>{subscribe_links(f"ics/{sc.id}/{lv}.ics", "este nivel")}</td></tr>')
    out.append("</tbody></table>")
    out.append(f'<p>{subscribe_links(f"ics/{sc.id}.ics", "Todos los niveles")}</p>')

    out.append('<table class="events"><thead><tr><th>Fechas</th><th>Qué</th><th>Niveles</th>'
               '<th>Norma</th></tr></thead><tbody>')
    for ev in events_for(sc, None):
        if ev.type in ("inicio", "fin"):
            continue
        lv = ("Todos" if set(ev.levels) == set(LEVELS)
              else ", ".join(LEVEL_NAMES[x] for x in ev.levels))
        src = sc.sources[ev.source]
        ref = f" ({e(ev.ref)})" if ev.ref else ""
        out.append(
            f'<tr data-levels="{levels_attr(ev.levels)}" data-end="{ev.end.isoformat()}">'
            f'<td class="d">{fmt_range(ev.start, ev.end)}</td>'
            f'<td><span class="tag {ev.type}">{TYPE_NAMES[ev.type]}</span> {e(ev.name)}</td>'
            f'<td>{e(lv)}</td>'
            f'<td><a href="{e(src["url"])}" rel="noopener">{e(ev.source)}</a>{ref}</td></tr>')
    out.append("</tbody></table>")

    if sc.notes:
        out.append("<details><summary>Notas</summary><ul>")
        out.extend(f"<li>{e(n)}</li>" for n in sc.notes)
        out.append("</ul></details>")
    out.append('<details><summary>Fuentes</summary><ul class="small">')
    for key, s in sc.sources.items():
        extra = []
        if s.get("cve"):
            extra.append(f"CVE {e(str(s['cve']))}")
        if s.get("sha256"):
            extra.append(f"SHA-256 <code>{e(str(s['sha256'])[:12])}…</code>")
        tail = f" · {' · '.join(extra)}" if extra else ""
        out.append(f'<li><b>{e(key)}</b>: <a href="{e(s["url"])}" rel="noopener">{e(s["title"])}</a>'
                   f" · publicado el {e(str(s['published']))}{tail}</li>")
    out.append("</ul></details></section>")
    return "\n".join(out)


def render(scopes: list[Scope], gaps: list[dict], built: dt.date) -> str:
    course = scopes[0].course
    options = "\n".join(f'<option value="{e(sc.id)}">{e(sc.name)}</option>' for sc in scopes)
    level_opts = "\n".join(f'<option value="{lv}">{e(LEVEL_NAMES[lv])}</option>' for lv in LEVELS)
    gap_items = "\n".join(
        f"<li><b>{e(g['name'])}</b>: {e(g.get('reason') or g.get('norm', ''))}</li>" for g in gaps)
    cards = "\n".join(scope_card(sc) for sc in scopes)
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Calendario escolar {course} en ICS por comunidad y provincia</title>
<meta name="description" content="Calendario escolar {course} de cada comunidad autónoma y provincia en ICS (Google Calendar, Outlook, iPhone), con la norma oficial de cada fecha.">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header>
<h1>Calendario escolar {course}</h1>
<p>El curso de cada comunidad y provincia en un calendario al que te suscribes una vez. Cada fecha sale del boletín o la resolución oficial, enlazada abajo. {len(scopes)} ámbitos con fuente oficial; {len(gaps)} pendientes.</p>
<p class="warn">{e(DISCLAIMER)}</p>
</header>
<nav class="row">
<label>Comunidad o provincia <select id="scope"><option value="">Todas</option>
{options}
</select></label>
<label>Nivel <select id="level"><option value="">Todos</option>
{level_opts}
</select></label>
</nav>
<p class="small">«webcal» abre la app de calendario del sistema (iPhone, Mac, Outlook); «Google» la añade a Google Calendar. Si una fecha se corrige, la suscripción se actualiza sola.</p>
<main>
{cards}
</main>
<section id="gaps">
<h2>Pendientes</h2>
<p>Sin fechas comprobadas en el texto oficial, así que no salen en ningún ICS:</p>
<ul>
{gap_items}
</ul>
<p>Si tienes el PDF del boletín, <a href="{REPO}/issues/new">abre una issue</a> con el enlace.</p>
</section>
<section>
<h2>Datos</h2>
<ul>
<li><a href="calendario-escolar-{course}.json">calendario-escolar-{course}.json</a>: ámbitos, eventos, fuentes y pendientes.</li>
<li><a href="openholidays/holidays.school.{course}.csv">holidays.school.{course}.csv</a>: el formato de <a href="https://github.com/openpotato/openholidaysapi.data">OpenHolidays</a> (infantil y primaria).</li>
</ul>
</section>
<footer>
<p>Generado el {built.isoformat()} · <a href="{REPO}">código y datos</a> (MIT) · ¿Una fecha mal? <a href="{REPO}/issues/new">Abre una issue</a> con la norma.</p>
</footer>
<script src="app.js"></script>
</body>
</html>
"""


APP_JS = """// Filtra por ámbito y nivel y atenúa lo que ya ha pasado. Sin JS se ve todo.
(function () {
  var scopeSel = document.getElementById('scope');
  var levelSel = document.getElementById('level');
  var today = new Date().toISOString().slice(0, 10);
  document.querySelectorAll('tr[data-end]').forEach(function (tr) {
    if (tr.getAttribute('data-end') < today) tr.classList.add('past');
  });
  function apply() {
    var s = scopeSel.value, l = levelSel.value;
    document.querySelectorAll('section.scope').forEach(function (sec) {
      sec.hidden = !!s && sec.getAttribute('data-id') !== s;
    });
    document.querySelectorAll('tr[data-levels]').forEach(function (tr) {
      tr.hidden = !!l && tr.getAttribute('data-levels').split(' ').indexOf(l) < 0;
    });
    var q = [];
    if (s) q.push('a=' + s);
    if (l) q.push('n=' + l);
    history.replaceState(null, '', q.length ? '?' + q.join('&') : location.pathname);
  }
  var p = new URLSearchParams(location.search);
  var hash = location.hash.slice(1);
  if (p.get('a')) scopeSel.value = p.get('a'); else if (hash && document.getElementById(hash)) scopeSel.value = hash;
  if (p.get('n')) levelSel.value = p.get('n');
  scopeSel.addEventListener('change', apply);
  levelSel.addEventListener('change', apply);
  apply();
})();
"""

STYLE = """:root { --fg: #1b1b1b; --muted: #5c5c5c; --line: #ddd; --accent: #0b5cad; --warn: #fff4d6; }
* { box-sizing: border-box; }
body { font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; color: var(--fg); margin: 0 auto; max-width: 980px; padding: 1rem; }
h1 { margin-bottom: .2rem; }
h2 { border-bottom: 1px solid var(--line); padding-bottom: .2rem; margin-top: 2rem; }
a { color: var(--accent); }
a.anchor { font-size: .8em; text-decoration: none; color: var(--muted); }
.warn { background: var(--warn); padding: .5rem .75rem; border-radius: 4px; }
.row { display: flex; flex-wrap: wrap; gap: 1rem; margin: .5rem 0; position: sticky; top: 0; background: #fff; padding: .4rem 0; }
label { display: flex; flex-direction: column; font-size: .9rem; gap: .2rem; }
select { font: inherit; padding: .25rem .4rem; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0; }
th, td { text-align: left; padding: .3rem .4rem; border-bottom: 1px solid var(--line); vertical-align: top; }
td.d { white-space: nowrap; font-variant-numeric: tabular-nums; }
tr.past { color: var(--muted); }
.tag { font-size: .8rem; padding: 0 .3rem; border-radius: 3px; background: #eee; }
.tag.vacaciones { background: #d9f2dd; }
.tag.festivo { background: #f6e0e0; }
.tag.no_lectivo { background: #e3e9f7; }
.sub { white-space: nowrap; }
details { margin: .3rem 0; }
.small { font-size: .85rem; color: var(--muted); }
footer { margin-top: 2rem; color: var(--muted); font-size: .9rem; }
@media (max-width: 640px) { table.events th:nth-child(3), table.events td:nth-child(3) { display: none; } .sub { white-space: normal; } }
"""


def build_site(out: Path, scopes: list[Scope] | None = None, gaps: list[dict] | None = None,
               built: dt.date | None = None) -> list[Path]:
    scopes = scopes if scopes is not None else load_all()
    gaps = gaps if gaps is not None else load_gaps()
    files = build(out, scopes, gaps)
    for name, text in (("index.html", render(scopes, gaps, built or dt.date.today())),
                       ("app.js", APP_JS), ("style.css", STYLE), (".nojekyll", "")):
        p = out / name
        p.write_text(text, encoding="utf-8")
        files.append(p)
    return files
