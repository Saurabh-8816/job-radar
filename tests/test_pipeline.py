"""End-to-end runs against saved pages, with the network and the clock stubbed out."""

from conftest import TODAY, district_source, fixture_text

from radar import pipeline
from radar.fetch import Response
from radar.store import Store

NEW_ROW = """
<tr><td>Recruitment of Data Entry Operator (Contractual) – Collector Office, Kondagaon</td>
<td><p>Recruitment of Data Entry Operator</p></td><td>24/10/2026</td><td>15/11/2026</td>
<td><span class="pdf-downloads"><a class="pdf-download-link" href="https://cdn.s3waas.gov.in/x/deo-2026.pdf">View (100 KB)</a></span></td></tr>
"""


def _run(monkeypatch, tmp_path, html, capsys):
    src = district_source("Kondagaon")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {u: Response(u, True, 200, text=html) for u in urls})
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "t.db")
    stats = pipeline.run(opts)
    return stats, capsys.readouterr().out


def test_first_run_reports_open_matches_once(monkeypatch, tmp_path, capsys):
    html = fixture_text("kondagaon_recruitment.html")
    stats, out = _run(monkeypatch, tmp_path, html, capsys)
    assert stats["items_baseline"] >= 3 and stats["items_new"] == 0
    assert stats["alerts"] == 1                       # Assistant Programmer, closes 06/11 — still open
    assert "Assistant Programmer" in out and "13 days left" in out

    stats, out = _run(monkeypatch, tmp_path, html, capsys)   # same page again
    assert stats["items_new"] == 0 and stats["alerts"] == 0


def test_new_row_on_later_run_alerts(monkeypatch, tmp_path, capsys):
    html = fixture_text("kondagaon_recruitment.html")
    _run(monkeypatch, tmp_path, html, capsys)
    with_new = html.replace("</tbody>", NEW_ROW + "</tbody>", 1)
    assert with_new != html
    stats, out = _run(monkeypatch, tmp_path, with_new, capsys)
    assert stats["items_new"] == 1 and stats["alerts"] == 1
    assert "Data Entry Operator" in out and "22 days left" in out


def test_digest_skips_closed_notices_and_never_repeats(tmp_path):
    from radar import digest
    from radar.classify import Verdict
    from radar.models import Item

    store = Store(tmp_path / "d.db")
    src = district_source("Durg")
    store.sync_source(src)
    for title, deadline in [("Closed last week", "2026-10-20"), ("Closing tomorrow", "2026-10-25"),
                            ("Open next month", "2026-11-20")]:
        item = Item(source_id=src.id, title=title, url=f"https://x/{title}.pdf", notice_url=src.url,
                    docs=[("View", f"https://x/{title}.pdf")], end_date=deadline)
        row_id = store.insert_item(item, baseline=False)
        store.save_verdict(row_id, Verdict("new", "B", [], [], deadline))
    text, ids = digest.build(store, today=TODAY)
    assert "Closed last week" not in text
    assert text.count(">Closing tomorrow<") == 1   # visible link text, not the URL
    assert "Open next month" in text
    assert len(ids) == 3   # all marked digested, including the closed one


def _watch_page(n, prefix="Recruitment of Project Associate"):
    rows = "".join(f'<li><a href="/jobs/advt-{prefix[:3]}-{i}.pdf">{prefix} No. {i} (CSE)</a></li>' for i in range(n))
    return f"<html><body><ul>{rows}</ul></body></html>"


def _run_watch(monkeypatch, tmp_path, pages):
    from radar.models import Source
    srcs = [Source(id=f"inst-{n}", name=f"Institute {n}", kind="watch", url=f"https://inst{n}.ac.in/jobs",
                   group="academic", filter_jobs=True) for n in range(len(pages))]
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: srcs)
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
        u: Response(u, True, 200, text=pages[i]) for i, u in enumerate(urls)})
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    return pipeline.run(pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False,
                                            db_path=tmp_path / "w.db"))


def test_link_format_churn_is_absorbed_and_flagged(monkeypatch, tmp_path):
    _run_watch(monkeypatch, tmp_path, [_watch_page(3)])                       # baseline
    stats = _run_watch(monkeypatch, tmp_path, [_watch_page(40, "Recruitment of Project Engineer")])
    assert stats["alerts"] == 0 and stats["items_new"] == 0
    assert stats["sources_churned"] == 1
    store = Store(tmp_path / "w.db")
    assert "absorbed" in store.unhealthy_sources()[0]["note"]


def test_a_few_new_links_still_alert(monkeypatch, tmp_path):
    _run_watch(monkeypatch, tmp_path, [_watch_page(3)])
    stats = _run_watch(monkeypatch, tmp_path, [_watch_page(5)])
    assert stats["items_new"] == 2 and stats["alerts"] == 2


def test_alert_on_rule_and_shifting_row_numbers(monkeypatch, tmp_path):
    # CTSP: numbered rows of token links; a new typing-test session pushes the old rows down.
    from radar.models import Source
    src = Source(id="ctsp", name="CTSP", kind="watch", url="https://ctsp.cg.nic.in/n.aspx", group="cg-state",
                 filter_jobs=False, alert_on=r"^(?!.*परिणाम).*(विज्ञापन|आयोजन)")
    row = '<tr><td>{n} {t} <a href="FileViewer.ashx?t={k}">क्लिक करे</a></td></tr>'
    result = ("मई सेशन मुद्रलेखन 8000 की-डिप्रेशन कौशल परीक्षा परिणाम", "AbCdEfGhIjKlMnOpQrSt12345")
    session = ("मुद्रलेखन 8000 की-डिप्रेशन कौशल परीक्षा आयोजन संबंधी सूचना", "ZyXwVuTsRqPoNmLkJiHg98765")
    page = lambda rows: "<table>" + "".join(row.format(n=i + 1, t=t, k=k) for i, (t, k) in enumerate(rows)) + "</table>"
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "c.db")
    for rows in ([result], [session, result]):
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text=page(rows)) for u in urls})
        stats = pipeline.run(opts)
    assert stats["items_new"] == 1 and stats["alerts"] == 1


def test_tracked_application_notices_are_instant_and_labelled(monkeypatch, tmp_path):
    # The user applied for DEO: an admit-card notice (an "update" elsewhere) must alert, marked as theirs.
    from radar.models import Source
    from radar.notify import format_alert
    src = Source(id="cspc", name="CG Power Companies", kind="watch", url="https://cspc.example/rec",
                 group="cg-state", filter_jobs=False, alert_on=r"notice dated 07\.?\s*aug",
                 track="CSPC 2026 DEO")
    rows = ['<li><a href="/a.pdf">Notice dated 07.Aug.2026 - Advertisement</a></li>',
            '<li><a href="/b.pdf">Notice dated 07.Aug.2026 - Admit card for CBT</a></li>',
            '<li><a href="/c.pdf">Apprenticeship 2026-27 result</a></li>']
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "t.db")
    for page in (rows[:1], rows):
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text="<ul>" + "".join(page) + "</ul>") for u in urls})
        stats = pipeline.run(opts)
    store = Store(tmp_path / "t.db")
    got = {r["title"]: r for r in store.db.execute("SELECT * FROM items WHERE baseline=0")}
    admit = next(r for t, r in got.items() if "Admit card" in t)
    assert admit["tier"] == "A" and admit["kind"] == "new" and stats["alerts"] == 1
    assert "your application: CSPC 2026 DEO" in admit["reasons"]
    assert "YOUR APPLICATION" in format_alert(admit, store.source_of("cspc"))
    other = next(r for t, r in got.items() if "Apprenticeship" in t)
    assert "your application" not in (other["reasons"] or "")


def test_alert_only_source_pings_fresher_roles_and_keeps_the_rest_quiet(monkeypatch, tmp_path):
    from radar.models import Source
    src = Source(id="corp", name="Co", kind="watch", url="https://co.example/careers", group="corporate",
                 filter_jobs=False, alert_on=r"^(?!.*\bsenior\b).*\b(developer|engineer)\b", alert_only=True)
    rows = ['<li><a href="/a">Careers home</a></li>',
            '<li><a href="/b">Junior Python Developer</a></li><li><a href="/c">Senior Java Engineer</a></li>']
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "co.db")
    for page in (rows[:1], rows):
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text="<ul>" + "".join(page) + "</ul>") for u in urls})
        stats = pipeline.run(opts)
    tiers = {r["title"]: r["tier"] for r in Store(tmp_path / "co.db").db.execute("SELECT * FROM items WHERE baseline=0")}
    assert tiers == {"Junior Python Developer": "A", "Senior Java Engineer": "C"} and stats["alerts"] == 1


def test_same_notice_on_two_institute_pages_alerts_once(monkeypatch, tmp_path):
    empty = "<html><body><p>none</p></body></html>"
    _run_watch(monkeypatch, tmp_path, [empty, empty])
    same = ('<html><body><li><a href="https://{h}/a.pdf">Walk-in interview for Project Associate-I '
            'in Computer Science, Advt 22/2026</a></li></body></html>')
    stats = _run_watch(monkeypatch, tmp_path, [same.format(h="one.in"), same.format(h="two.in")])
    assert stats["items_new"] == 2 and stats["duplicates"] == 1 and stats["alerts"] == 1



def test_newly_watched_page_does_not_resend_an_open_notice(monkeypatch, tmp_path):
    """A new NIELIT centre's first run sends its open notices, but not the ones it copied
    from headquarters' list, which already alerted."""
    from radar.models import Source
    page = ('<html><body><li><a href="https://{h}/a">Walk-in interview for Project Associate-I in '
            'Computer Science, Advt 22/2026. Last date 30.11.2026</a></li></body></html>')
    hq, centre = (Source(id=i, name=i, kind="watch", url=f"https://{i}.in/jobs", group="central")
                  for i in ("hq", "centre"))
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)

    def run(srcs):
        monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: srcs)
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text=page.format(h=u.split("/")[2])) for u in urls})
        return pipeline.run(pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False,
                                                db_path=tmp_path / "d.db"))
    assert run([hq])["alerts"] == 1
    stats = run([hq, centre])
    assert stats["duplicates"] == 1 and stats["alerts"] == 0

def test_alerts_stay_queued_when_telegram_is_not_configured(monkeypatch, tmp_path, capsys):
    for var in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(var, raising=False)
    src = district_source("Kondagaon")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    html = fixture_text("kondagaon_recruitment.html")
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {u: Response(u, True, 200, text=html) for u in urls})
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=False, read_docs=False, build_site=False, db_path=tmp_path / "q.db")
    pipeline.run(opts)
    assert "Telegram not configured" in capsys.readouterr().out
    store = Store(tmp_path / "q.db")
    assert len(store.alerts_due(TODAY.isoformat())) == 1     # still waiting, not lost

    monkeypatch.setattr(pipeline.Telegram, "_call", lambda self, method, **p: {"ok": True, "result": []})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    stats = pipeline.run(opts)                                # secrets fixed: it goes out now
    assert stats["alerts"] == 1
    assert Store(tmp_path / "q.db").alerts_due(TODAY.isoformat()) == []


def test_javascript_sources_go_through_the_browser(monkeypatch, tmp_path):
    from radar.models import Source
    from radar import render
    plain = Source(id="plain", name="Plain", kind="watch", url="https://plain.example/jobs", group="central")
    js = Source(id="nielit", name="NIELIT", kind="watch", url="https://www.nielit.gov.in/form?formName=Recruitments",
                group="central", render=True)
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [plain, js])
    fetched, rendered = [], []
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: fetched.extend(urls) or {
        u: Response(u, True, 200, text="<p>none</p>") for u in urls})
    monkeypatch.setattr(render, "render_many", lambda urls, **kw: rendered.extend(urls) or {
        u: Response(u, True, 200, text='<li><a href="/blog?x=1">Walk in Interview for Consultant (IT)</a></li>')
        for u in urls})
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    stats = pipeline.run(pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False,
                                             db_path=tmp_path / "r.db"))
    assert fetched == [plain.url] and rendered == [js.url]
    assert stats["items_baseline"] == 1


def test_without_a_browser_rendered_sources_fail_softly(monkeypatch):
    from radar import render
    monkeypatch.setattr(render, "available", lambda: False)
    out = render.render_many(["https://ssc.gov.in/"])
    assert not out["https://ssc.gov.in/"].ok and "pip install playwright" in out["https://ssc.gov.in/"].error


def test_failures_are_counted_for_health(monkeypatch, tmp_path):
    src = district_source("Kondagaon")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "fetch_many",
                        lambda urls, **kw: {u: Response(u, False, error="ConnectionError") for u in urls})
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "f.db")
    for _ in range(3):
        pipeline.run(opts)
    store = Store(tmp_path / "f.db")
    unhealthy = store.unhealthy_sources()
    assert [s["id"] for s in unhealthy] == [src.id]
    assert unhealthy[0]["consecutive_failures"] == 3


def test_source_moved_to_a_new_page_is_indexed_quietly_again(tmp_path):
    from dataclasses import replace
    store = Store(tmp_path / "m.db")
    src = district_source("Durg")
    store.sync_source(src)
    store.source_ok(src.id, "ok", 3, baselined=True)
    store.sync_source(src)                              # same page: stays baselined
    assert store.is_baselined(src.id)
    store.sync_source(replace(src, url="https://durg.gov.in/en/careers/"))
    assert not store.is_baselined(src.id)


def test_a_crashing_parser_fails_only_its_own_source(monkeypatch, tmp_path, capsys):
    def boom(source, html, url):
        raise ValueError("odd page")
    monkeypatch.setattr(pipeline, "parse", boom)
    stats, out = _run(monkeypatch, tmp_path, "<html></html>", capsys)
    assert stats["sources_unrecognized"] == 1 and "parser crashed" in out


def test_a_crashing_advert_reader_marks_only_that_notice(monkeypatch, tmp_path, capsys):
    def boom(*a, **kw):
        raise RuntimeError("bad pdf")
    monkeypatch.setattr(pipeline, "read_item_docs", boom)
    src = district_source("Kondagaon")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    html = fixture_text("kondagaon_recruitment.html")
    opts = pipeline.RunOptions(dry_run=True, read_docs=True, build_site=False, db_path=tmp_path / "t.db")
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {u: Response(u, True, 200, text=html) for u in urls})
    pipeline.run(opts)
    with_new = html.replace("</tbody>", NEW_ROW + "</tbody>", 1)
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {u: Response(u, True, 200, text=with_new) for u in urls})
    stats = pipeline.run(opts)
    assert stats["docs_error"] == 1 and "could not read the advert" in capsys.readouterr().out


def test_text_with_half_an_emoji_is_still_saved(tmp_path):
    # A page with a broken "&#55357;" entity stopped every run on 31 Oct 2026.
    from radar.classify import Verdict
    from radar.models import Item
    store = Store(tmp_path / "s.db")
    src = district_source("Durg")
    store.sync_source(src)
    broken = "Walk-in for Programmer \ud83d on 10/11/2026"
    row_id = store.insert_item(Item(source_id=src.id, title=broken, url="https://x/a.pdf", notice_url=src.url,
                                    docs=[("View", "https://x/a.pdf")]), baseline=False)
    store.save_verdict(row_id, Verdict("new", "A", [], [], None), doc_status="text", doc_text=broken)
    store.commit()
    row = store.get(row_id)
    assert row["title"] == row["doc_text"] == "Walk-in for Programmer  on 10/11/2026"


def test_old_notice_whose_key_changed_is_not_reported_again(tmp_path):
    """CPCB, Nov 2026: dropping row numbers from token-link keys made every old advert
    look new. The same URL already stored for the source means the same notice."""
    from radar.models import Item
    store = Store(tmp_path / "k.db")
    url = "https://cpcb.gov.in/openpdffile.php?id=Q2FyZWVyRmlsZXMvMjU1XzE3ODcyMjg1MzlfbWVkaWFwaG90bzg3MDYucGRm"
    page = "https://cpcb.gov.in/jobs.php"

    def item(key):
        return Item(source_id="cpcb", title="Advertisement for Scientists", url=url, notice_url=page, key_hint=key)

    first = store.insert_item(item("w:https://cpcb.gov.in/openpdffile.php|old"), baseline=True)
    assert first is not None
    assert store.insert_item(item("w:https://cpcb.gov.in/openpdffile.php|new"), baseline=False) is None
    assert store.get(first)["key"] == "w:https://cpcb.gov.in/openpdffile.php|new"
    # a different link is still new
    other = Item(source_id="cpcb", title="Walk-in JRF", url=url + "x", notice_url=page, key_hint="w:x|1")
    assert store.insert_item(other, baseline=False) is not None


def test_notices_sharing_a_portal_link_are_told_apart_by_title(tmp_path):
    """CSIR-IMMT, Nov 2026: every project-staff advert links to https://rects.immt.res.in/,
    so P87 looked like the already-seen P86 and was never reported."""
    from radar.models import Item
    from radar.parsers import watch
    store = Store(tmp_path / "p.db")
    page, portal = "https://www.immt.res.in/", "https://rects.immt.res.in/"

    # stored before the fix: keyed by the bare portal URL
    old = store.insert_item(Item(source_id="immt", title="Project Staff Recruitment via Advt No. PME/P86/2026",
                                 url=portal, notice_url=page), baseline=True)
    assert store.get(old)["key"] == portal

    def item(title):
        return Item(source_id="immt", title=title, url=portal, notice_url=page,
                    key_hint=watch.stable_key(portal, "", title, page))

    # P86 seen again under its new text-based key: same notice, not new
    assert store.insert_item(item("Project Staff Recruitment via Advt No. PME/P86/2026"), baseline=False) is None
    assert store.get(old)["key"].startswith("w:")
    # P87 on the same portal link: a new notice
    assert store.insert_item(item("Project Staff Recruitment Advertisement (Advt. No. PME/P87/2026)"),
                             baseline=False) is not None


def test_older_notices_merged_under_a_portal_url_surface_quietly_once(monkeypatch, tmp_path, capsys):
    """After the portal-root key change, older adverts that shared the portal link are
    recorded silently on the source's first run; later new ones alert normally."""
    from radar.models import Item, Source
    store = Store(tmp_path / "q.db")
    page, portal = "https://www.immt.res.in/", "https://rects.immt.res.in/"
    store.insert_item(Item(source_id="immt", title="Project Staff Recruitment via Advt No. PME/P86/2026",
                           url=portal, notice_url=page), baseline=True)
    url_only = store.url_only_keys("immt")
    p85 = Item(source_id="immt", title="Project Staff Recruitment (Advt No. PME/P85/2026)", url=portal,
               notice_url=page, key_hint="w:https://rects.immt.res.in|p85")
    assert store.surfaced_sibling(p85, url_only)
    other = Item(source_id="immt", title="x", url="https://rects.immt.res.in/apply", notice_url=page, key_hint="w:y|1")
    assert not store.surfaced_sibling(other, url_only)


def test_session_tokens_in_the_path_do_not_make_a_link_new():
    from radar.parsers.watch import stable_key
    a = stable_key("https://www.ireda.in/IredaWebPortal/careers;jsessionid=023E91146640DB983C566472A3FBD586", "Careers", "", "https://www.ireda.in/")
    b = stable_key("https://www.ireda.in/IredaWebPortal/careers;jsessionid=C7C670E71B7DC5E0A630D393AA41D00D", "Careers", "", "https://www.ireda.in/")
    assert a and a == b
    t1 = "https://ipft.gov.in/page/eyJpdiI6InZJblBwM3FNL3ZDcHhpbUpMbUhOT2c9PSIsInZhbHVlIjoiN3ZoTWxI"
    t2 = "https://ipft.gov.in/page/eyJpdiI6IkYvR3N5eVFQRityRUV2c0hsY01jYkE9PSIsInZhbHVlIjoiOHkxOXhN"
    assert stable_key(t1, "Project Staff", "", "https://ipft.gov.in/") == stable_key(t2, "Project Staff", "", "https://ipft.gov.in/")
    assert stable_key("https://x.gov.in/recruitment/notice-12", "Notice", "", "https://x.gov.in/") is None


def test_careers_menu_link_is_not_alerted():
    from radar.pipeline import _NAV_LINK
    assert _NAV_LINK.match("Recruitment Notifications") and _NAV_LINK.match("Results & Merit Lists") and _NAV_LINK.match("Careers") and _NAV_LINK.match("Career at IRDAI") and _NAV_LINK.match("Project Staff")
    assert not _NAV_LINK.match("Recruitment of Assistant Programmer") and not _NAV_LINK.match("Careers – Junior Engineer (IT) advert")
