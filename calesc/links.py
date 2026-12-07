"""Comprobador semanal de fuentes: `python -m calesc links [--report report.md]`.

Descarga la URL de cada fuente de `data/*.yaml` y la compara con `data/links.json` (pasada anterior):

- si la respuesta es un PDF y la fuente trae `sha256`, compara el hash: un cambio es `pdf_changed`
  (corrección de errores en el boletín, anexo nuevo…) y hay que releer las fechas;
- una fuente que falla dos pasadas seguidas es `down`; una sola vez es `flaky` y no se avisa;
- 401/403/429 son muros contra robots: se guardan como `blocked` y no se avisa;
- una fuente que vuelve a responder después de `down` es `recovered`.

El informe solo se escribe si hay algo que mirar; el workflow abre una issue con él.
Sale siempre con código 0.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .data import DATA, load_all

STATE = DATA / "links.json"
UA = "calendario-escolar-es source checker (+https://github.com/jesusborobia3/calendario-escolar-es)"
TIMEOUT = 40
PAUSE = 1.0
BLOCKED = {401, 403, 429}


def collect(scopes) -> dict[str, dict]:
    """URL → {where: [ámbito:fuente], sha256: hash o None}."""
    out: dict[str, dict] = {}
    for sc in scopes:
        for key, s in sc.sources.items():
            ent = out.setdefault(s["url"], {"where": [], "sha256": None})
            ent["where"].append(f"{sc.id}:{key}")
            if s.get("sha256"):
                ent["sha256"] = str(s["sha256"])
    return out


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read()
            ctype = r.headers.get("Content-Type", "")
            return {"status": r.status, "pdf": body[:5] == b"%PDF-" or "pdf" in ctype,
                    "sha256": hashlib.sha256(body).hexdigest()}
    except urllib.error.HTTPError as ex:
        return {"status": ex.code}
    except Exception as ex:  # noqa: BLE001 - timeouts, DNS, TLS: todo cuenta como caída
        return {"status": 0, "error": type(ex).__name__}


def classify(url: str, ent: dict, res: dict, prev: dict) -> tuple[str, dict]:
    """Devuelve (estado, registro nuevo). Estados: ok, blocked, flaky, down, recovered, pdf_changed."""
    status = res.get("status", 0)
    was = prev.get("state")
    fails = prev.get("fails", 0)
    rec = {"where": ent["where"], "status": status}
    if status in BLOCKED:
        return "blocked", {**rec, "state": "blocked", "fails": 0}
    if not (200 <= status < 400):
        fails += 1
        st = "down" if fails >= 2 else "flaky"
        return st, {**rec, "state": st, "fails": fails, "error": res.get("error")}
    rec["fails"] = 0
    if res.get("pdf") and ent.get("sha256") and res.get("sha256") != ent["sha256"]:
        rec["seen_sha256"] = res["sha256"]
        return "pdf_changed", {**rec, "state": "pdf_changed"}
    st = "recovered" if was == "down" else "ok"
    return st, {**rec, "state": "ok"}


REPORT_TITLES = {
    "pdf_changed": "El PDF ha cambiado: hay que releer las fechas",
    "down": "No responde en dos pasadas seguidas",
    "recovered": "Vuelve a responder",
}


def report(results: dict[str, tuple[str, dict]]) -> str:
    parts = []
    for st, title in REPORT_TITLES.items():
        rows = [(u, r) for u, (s, r) in results.items() if s == st]
        if not rows:
            continue
        parts.append(f"## {title}\n")
        for u, r in rows:
            extra = f" (HTTP {r['status']})" if st == "down" else ""
            parts.append(f"- {u}{extra} — {', '.join(r['where'])}")
        parts.append("")
    if not parts:
        return ""
    head = ("Comprobación semanal de las fuentes oficiales. Si un PDF ha cambiado, compara las fechas "
            "con `data/<ámbito>.yaml` y actualiza el `sha256`.\n\n")
    return head + "\n".join(parts)


def run(urls: dict[str, dict], prev: dict, fetcher=fetch, pause: float = PAUSE):
    results = {}
    for i, (url, ent) in enumerate(sorted(urls.items())):
        if i and pause:
            time.sleep(pause)
        results[url] = classify(url, ent, fetcher(url), prev.get(url, {}))
    return results


def main(argv: list[str]) -> int:
    out = None
    if "--report" in argv:
        out = Path(argv[argv.index("--report") + 1])
    prev = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    prev = prev.get("links", {})
    results = run(collect(load_all()), prev)
    STATE.write_text(json.dumps({"checked": dt.date.today().isoformat(),
                                 "links": {u: r for u, (_, r) in results.items()}},
                                ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for st, _ in results.values():
        counts[st] = counts.get(st, 0) + 1
    print(f"{len(results)} fuentes: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    text = report(results)
    if out is not None:
        out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
