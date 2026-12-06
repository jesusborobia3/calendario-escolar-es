"""Lee un calendario escolar en PDF de colores: para cada palabra, el color del
rectángulo relleno más pequeño que la contiene. Uso: python colorcal.py f.pdf"""
import sys
import pymupdf

doc = pymupdf.open(sys.argv[1])
for pno, page in enumerate(doc):
    fills = [(pymupdf.Rect(d["rect"]), tuple(round(c, 2) for c in d["fill"]))
             for d in page.get_drawings() if d.get("fill") is not None]
    for d in []:
        if d.get("fill") is None:
            continue
        for it in d["items"]:
            if it[0] == "re":
                fills.append((pymupdf.Rect(it[1]), tuple(round(c, 2) for c in d["fill"])))
            elif it[0] == "qu":
                fills.append((it[1].rect, tuple(round(c, 2) for c in d["fill"])))
    if not fills:
        fills = [(pymupdf.Rect(d["rect"]), tuple(round(c, 2) for c in d["fill"]))
                 for d in page.get_drawings() if d.get("fill") is not None]
    print("page", pno, "fills", len(fills), "size", page.rect)
    for w in page.get_text("words"):
        x0, y0, x1, y1, txt = w[:5]
        c = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        best = None
        for r, col in fills:
            if c in r and r.width < 200 and (best is None or r.get_area() < best[0].get_area()):
                best = (r, col)
        col = best[1] if best else None
        print(f"{round(x0):4d} {round(y0):4d} {txt!r:25} {col}")
