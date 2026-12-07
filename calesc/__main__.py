import sys

from .data import LEVELS, load_all, load_gaps, validate_all


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    cmd = argv[0] if argv else "validate"
    if cmd == "validate":
        errs = validate_all()
        for e in errs:
            print("ERROR", e)
        n = len(load_all())
        print(f"{n} ámbitos, {len(load_gaps())} pendientes, {len(errs)} errores")
        return 1 if errs else 0
    if cmd == "summary":
        for sc in load_all():
            ini = {lv: e.start for e in sc.events if e.type == "inicio" for lv in e.levels}
            fin = {lv: e.start for e in sc.events if e.type == "fin" for lv in e.levels}
            xmas = next((e for e in sc.events if e.type == "vacaciones" and e.start.month == 12), None)
            print(f"{sc.id:10} {ini.get(LEVELS[0])} → {fin.get(LEVELS[0])}  Navidad {xmas.start} – {xmas.end}")
        return 0
    if cmd == "build":
        from pathlib import Path

        from .export import build
        errs = validate_all()
        if errs:
            for e in errs:
                print("ERROR", e)
            return 1
        out = Path(argv[1] if len(argv) > 1 else "dist")
        files = build(out)
        print(f"{len(files)} archivos en {out}/")
        return 0
    if cmd == "site":
        from pathlib import Path

        from .site import build_site
        errs = validate_all()
        if errs:
            for e in errs:
                print("ERROR", e)
            return 1
        out = Path(argv[1] if len(argv) > 1 else "_site")
        files = build_site(out)
        print(f"{len(files)} archivos en {out}/")
        return 0
    if cmd == "links":
        from .links import main as links_main
        return links_main(argv[1:])
    print("uso: python -m calesc [validate|summary|build [dir]|site [dir]|links [--report f]]")
    return 2


if __name__ == "__main__":
    sys.exit(main())
