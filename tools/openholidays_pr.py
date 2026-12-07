"""Prepara los archivos de una PR a openpotato/openholidaysapi.data.

OpenHolidays guarda un CSV por comunidad: src/es/holidays/holidays.school.<xx>.csv
(Andalucía, uno por provincia). Este script toma esos archivos tal cual están en
upstream (rama develop), les añade al final las filas 2026-2027 de nuestro CSV
que caen en esa comunidad y escribe el resultado en otra carpeta, con el mismo
formato que upstream: BOM, `;` y saltos de línea LF.

Uso:
    python tools/openholidays_pr.py <csv_nuestro> <dir_upstream> <dir_salida>

No descarga nada: <dir_upstream> son los CSV de upstream ya bajados.
Si upstream ya tiene una fila con la misma comunidad, tipo y fechas, no se duplica.
"""
from __future__ import annotations

import sys
from pathlib import Path

HEADER = "Id;Country;StartDate;EndDate;Type;RegionalScope;Name;Subdivisions"


def read_rows(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    lines = [l for l in text.split("\n") if l.strip()]
    if not lines or lines[0] != HEADER:
        raise ValueError(f"{path}: cabecera inesperada")
    return lines[1:]


def region_of(row: str) -> str:
    subs = row.split(";")[7].split(",")
    regions = {s.split("-")[0].lower() for s in subs}
    if len(regions) != 1:
        raise ValueError(f"fila con varias comunidades: {row}")
    return regions.pop()


def key(row: str) -> tuple:
    f = row.split(";")
    return (f[2], f[3], f[4], f[7])


def merge(ours: list[str], upstream_dir: Path, out_dir: Path) -> dict[str, int]:
    by_region: dict[str, list[str]] = {}
    for row in ours:
        by_region.setdefault(region_of(row), []).append(row)
    added: dict[str, int] = {}
    for region, rows in sorted(by_region.items()):
        src = upstream_dir / f"holidays.school.{region}.csv"
        if not src.exists():
            raise FileNotFoundError(f"falta {src} (¿comunidad dividida por provincia?)")
        existing = read_rows(src)
        seen = {key(r) for r in existing}
        new = [r for r in sorted(rows, key=lambda r: (r.split(';')[2], r.split(';')[7])) if key(r) not in seen]
        out = out_dir / src.name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("﻿" + "\n".join([HEADER, *existing, *new]) + "\n", encoding="utf-8")
        added[region] = len(new)
    return added


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    ours = read_rows(Path(argv[0]))
    added = merge(ours, Path(argv[1]), Path(argv[2]))
    for region, n in added.items():
        print(f"{region}: +{n}")
    print(f"total: +{sum(added.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
