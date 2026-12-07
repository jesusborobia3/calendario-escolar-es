# Lanzamiento

- Repo: https://github.com/jesusborobia3/calendario-escolar-es
- Web: https://jesusborobia3.github.io/calendario-escolar-es/
- Pages: `build_type: workflow` (`pages.yml` en cada push a `main`).
- Topics: `calendario-escolar`, `ics`, `icalendar`, `spain`, `open-data`, `school-holidays`, `openholidays`.

## Good first issues

Cada una se cierra con una PR que añada o corrija un `data/<id>.yaml` con la fuente oficial (URL del boletín, fecha y SHA-256 del PDF). `python -m calesc validate` y `pytest` tienen que pasar.

1. **Andalucía: las 8 provincias.** Cada delegación territorial publica su resolución (mayo de 2026). Un archivo por provincia: `ES-AN-AL`, `ES-AN-CA`, `ES-AN-CO`, `ES-AN-GR`, `ES-AN-H`, `ES-AN-J`, `ES-AN-MA`, `ES-AN-SE`.
2. **Región de Murcia.** Resolución de 8-06-2026 (BORM 11-06-2026) con el anexo modificado el 12-07-2026. borm.es pone un captcha a los scripts, así que hace falta bajar el PDF a mano y calcular su hash.
3. **La Rioja.** Resolución 34/2026, de 14 de abril (BOR). larioja.org devuelve 403 a los scripts.
4. **Navarra.** Falta localizar si hay calendario único 2026-2027 o si cada centro fija el inicio.
5. **Cataluña: enlace directo al DOGC.** Ahora la fuente es una copia íntegra con CVE en la web de la Paeria; mejor el PDF del DOGC 9653.

## OpenHolidays

`tools/openholidays_pr.py` añade las filas 2026-2027 a los `holidays.school.<xx>.csv` de upstream (rama `develop`) sin tocar lo que ya hay. La PR la abre una persona (el token de la marca no abre PR en repos ajenos).
