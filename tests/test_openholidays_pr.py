import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "openholidays_pr", Path(__file__).resolve().parents[1] / "tools" / "openholidays_pr.py"
)
oh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oh)

OLD = "a;ES;2026-03-28;2026-04-05;School;Regional;ES Vacaciones de Pascua;MD"
NEW = "b;ES;2026-12-23;2027-01-06;School;Regional;ES Vacaciones de Navidad;MD"
NEW_AR = "c;ES;2027-02-18;2027-02-19;School;Local;ES X;AR-HU,AR-TE"


def write(p: Path, rows, crlf=False):
    sep = "\r\n" if crlf else "\n"
    p.write_text("﻿" + sep.join([oh.HEADER, *rows]) + sep, encoding="utf-8")


def test_merge_appends_lf_and_bom(tmp_path):
    up, out = tmp_path / "up", tmp_path / "out"
    up.mkdir()
    write(up / "holidays.school.md.csv", [OLD])
    write(up / "holidays.school.ar.csv", [])
    added = oh.merge([NEW, NEW_AR], up, out)
    assert added == {"ar": 1, "md": 1}
    raw = (out / "holidays.school.md.csv").read_bytes()
    assert raw.startswith("﻿".encode())
    assert b"\r" not in raw
    assert raw.decode("utf-8-sig").splitlines() == [oh.HEADER, OLD, NEW]


def test_merge_skips_duplicates(tmp_path):
    up, out = tmp_path / "up", tmp_path / "out"
    up.mkdir()
    write(up / "holidays.school.md.csv", [OLD, NEW.replace("b;", "zz;")])
    assert oh.merge([NEW], up, out) == {"md": 0}


def test_missing_upstream_file(tmp_path):
    (tmp_path / "up").mkdir()
    with pytest.raises(FileNotFoundError):
        oh.merge([NEW], tmp_path / "up", tmp_path / "out")


def test_mixed_regions_rejected():
    with pytest.raises(ValueError):
        oh.region_of("x;ES;2027-01-01;;School;Local;ES X;MD,AR-HU")


def test_reads_our_crlf_csv(tmp_path):
    p = tmp_path / "ours.csv"
    write(p, [NEW], crlf=True)
    assert oh.read_rows(p) == [NEW]
