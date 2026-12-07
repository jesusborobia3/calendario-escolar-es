import datetime as dt
import re
from html.parser import HTMLParser
from urllib.parse import unquote

from calesc.data import LEVELS, load_all, load_gaps
from calesc.links import classify, collect, report, run
from calesc.site import build_site, gcal, render, webcal


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs, self.ids = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "href" in a:
            self.hrefs.append(a["href"])
        if "id" in a:
            self.ids.append(a["id"])


def test_site_builds_and_local_links_exist(tmp_path):
    build_site(tmp_path, built=dt.date(2026, 12, 7))
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    p = Links()
    p.feed(html)
    local = [h for h in p.hrefs if not re.match(r"^(https?|webcal):|^#", h)]
    assert local, "sin enlaces locales"
    for h in local:
        assert (tmp_path / h).exists(), h
    for f in ("app.js", "style.css", ".nojekyll"):
        assert (tmp_path / f).exists()


def test_every_scope_has_card_and_subscriptions():
    scopes = load_all()
    html = render(scopes, load_gaps(), dt.date(2026, 12, 7))
    p = Links()
    p.feed(html)
    for sc in scopes:
        assert sc.id in p.ids
        for lv in LEVELS:
            assert webcal(f"ics/{sc.id}/{lv}.ics") in p.hrefs
        assert f"ics/{sc.id}.ics" in p.hrefs


def test_gaps_listed():
    gaps = load_gaps()
    html = render(load_all(), gaps, dt.date(2026, 12, 7))
    for g in gaps:
        assert g["name"] in html


def test_webcal_and_google():
    w = webcal("ics/ES-MD.ics")
    assert w == "webcal://jesusborobia3.github.io/calendario-escolar-es/ics/ES-MD.ics"
    g = gcal("ics/ES-MD.ics")
    assert g.startswith("https://calendar.google.com/calendar/r?cid=")
    assert unquote(g.split("cid=", 1)[1]) == w


def test_every_event_source_is_linked():
    scopes = load_all()
    html = render(scopes, load_gaps(), dt.date(2026, 12, 7))
    for sc in scopes:
        for s in sc.sources.values():
            assert s["url"].replace("&", "&amp;") in html


# ---------- comprobador de fuentes ----------

ENT = {"where": ["ES-MD:orden"], "sha256": "a" * 64}


def test_pdf_same_hash_is_ok():
    st, rec = classify("u", ENT, {"status": 200, "pdf": True, "sha256": "a" * 64}, {})
    assert st == "ok" and rec["fails"] == 0


def test_pdf_changed():
    st, rec = classify("u", ENT, {"status": 200, "pdf": True, "sha256": "b" * 64}, {})
    assert st == "pdf_changed" and rec["seen_sha256"] == "b" * 64


def test_html_page_not_hashed():
    st, _ = classify("u", ENT, {"status": 200, "pdf": False, "sha256": "b" * 64}, {})
    assert st == "ok"


def test_one_failure_is_flaky_two_is_down_then_recovered():
    st1, r1 = classify("u", ENT, {"status": 500}, {})
    assert st1 == "flaky"
    st2, r2 = classify("u", ENT, {"status": 0, "error": "TimeoutError"}, r1)
    assert st2 == "down"
    st3, _ = classify("u", ENT, {"status": 200, "pdf": True, "sha256": "a" * 64}, r2)
    assert st3 == "recovered"


def test_blocked_not_reported():
    st, _ = classify("u", ENT, {"status": 403}, {})
    assert st == "blocked"
    assert report({"u": (st, {"where": ["x"], "status": 403})}) == ""


def test_report_lists_changes():
    res = run({"https://a/1.pdf": ENT}, {}, fetcher=lambda u: {"status": 200, "pdf": True, "sha256": "c" * 64},
              pause=0)
    text = report(res)
    assert "El PDF ha cambiado" in text and "ES-MD:orden" in text


def test_collect_covers_all_sources():
    scopes = load_all()
    urls = collect(scopes)
    n = sum(len(sc.sources) for sc in scopes)
    assert sum(len(v["where"]) for v in urls.values()) == n
    assert all(u.startswith("https://") for u in urls)
