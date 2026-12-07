# calendario-escolar-es

School calendar 2026-2027 for each Spanish region (and province where it differs), with the official source of every date. `python -m calesc build` writes ICS feeds (one per region and one per region and school level), a JSON file and an OpenHolidays-style CSV.

Calendario escolar 2026-2027 por comunidad autónoma y provincia, con la norma oficial (BOCM, DOGC, resoluciones provinciales…) de cada fecha.

## Estado

| Ámbito | Norma | Estado |
|---|---|---|
| Comunidad de Madrid | Orden 2034/2026 (BOCM 04-06-2026) | ✅ |
| Cataluña | Ordre EDF/66/2026 (DOGC 9653) | ✅ |
| Castilla-La Mancha (5 provincias) | Resoluciones provinciales (Orden 79/2026) | ✅ |
| Comunitat Valenciana | Resolución de 15-06-2026 (DOGV 10387) | ✅ |
| Galicia | Orden de 4-06-2026 (DOG 110, 15-06-2026) | ✅ |
| Extremadura | Resolución de 15-06-2026 (DOE 116) | ✅ |
| Melilla | Resolución de la DG de Planificación y Gestión Educativa (10-06-2026) | ✅ |
| Canarias | Resolución de 17-03-2026 (BOC 61, 30-03-2026) | ✅ |
| Castilla y León | Orden EDU/478/2026 (BOCYL 101, 28-05-2026), cuadrada con el ICS de la Consejería | ✅ |
| Principado de Asturias | Resolución de 13-05-2026 (BOPA 103, 01-06-2026) | ✅ |
| Cantabria | Orden EDU/10/2026 (BOC 75, 21-04-2026, CVE-2026-3151); copia del PDF del BOC con hash | ✅ |
| Illes Balears | Resolución de 27-03-2026 (BOIB 41, 31-03-2026), modificada en el BOIB 82 (30-06-2026) solo en horarios | ✅ |
| Aragón (Huesca, Teruel y Zaragoza) | Resolución de 29-04-2025 (BOA 88, 12-05-2025), que aprueba los cursos 2025-26 y 2026-27; un archivo por provincia | ✅ |
| País Vasco | Cada centro fija su calendario dentro de unos mínimos | no se publica (ver `data/gaps.yaml`) |
| Ceuta | Calendario de la Dirección Provincial (12-06-2026), un PDF de colores leído con `tools/colorcal.py` (PyMuPDF) | ✅ |
| Resto | — | en `data/gaps.yaml` |

## Datos

`data/<id>.yaml`: un archivo por ámbito. Cada evento tiene `type` (`inicio`, `fin`, `vacaciones`, `festivo`, `no_lectivo`), `start`, `end`, `levels` (`infantil_primaria`, `eso`, `bachillerato`; si falta, todos) y `source`, que apunta a una fuente con URL oficial, fecha de publicación y hash SHA-256 del PDF. `kind: datos_oficiales` sirve para un ICS o dataset de la propia consejería.

Qué no está: fiestas locales, días de libre disposición que elige cada centro y fiestas de 2027 que la orden no enumera. **Manda el calendario de tu centro.**

## Exportar

```
python -m calesc build dist
```

Escribe en `dist/`:

- `ics/<id>.ics`: todo el curso del ámbito; si un evento es solo de algunos niveles, lo dice entre paréntesis.
- `ics/<id>/<nivel>.ics`: solo lo que afecta a `infantil_primaria`, `eso` o `bachillerato`.
- `calendario-escolar-2026-2027.json`: ámbitos, fuentes, eventos y huecos (`gaps`).
- `openholidays/holidays.school.2026-2027.csv`: mismo formato que los `holidays.school.*.csv` de [OpenHolidays](https://github.com/openpotato/openholidaysapi.data) (`;`, BOM, `School` y `EndOfLessons`). Es la vista de infantil y primaria, sin festivos (OpenHolidays los tiene en `holidays.public.csv`) y sin el verano, que depende del curso siguiente. Si todas las provincias de una comunidad comparten un periodo, sale una sola fila `Regional`.

Los ICS son deterministas: el UID sale del ámbito, el tipo, las fechas, los niveles y el nombre, y el `DTSTAMP`, de la fecha de la fuente. Si se corrige una fecha, el evento viejo desaparece de las suscripciones y entra el nuevo. Cada evento lleva en la descripción la norma, el apartado y el enlace.

## Web

```
python -m calesc site _site
```

Genera lo mismo que `build` y, encima, `index.html`: una ficha por ámbito con inicio y fin por nivel, vacaciones, festivos y días no lectivos, la norma de cada fecha y tres formas de suscribirse (`webcal://`, Google Calendar y descarga). Funciona sin JavaScript; `app.js` solo filtra por ámbito y nivel (`?a=ES-MD&n=eso`). `pages.yml` la publica en cada push a `main`.

## Fuentes vigiladas

`python -m calesc links --report report.md` descarga cada fuente y guarda el estado en `data/links.json`. Si el PDF de un boletín cambia de hash (una corrección de errores) o una fuente cae dos semanas seguidas, `links.yml` (los jueves) abre una issue `source-check`. Los 403 de los muros antirrobots no cuentan como caída.

## Validar

```
pip install -r requirements.txt
python -m calesc validate
python -m calesc summary
pytest
```

El validador rechaza fechas sin fuente oficial, solapes, fines antes de inicios y eventos fuera del curso.

## Licencia

Código: MIT. Datos: CC BY 4.0. Las fechas proceden de boletines oficiales.
