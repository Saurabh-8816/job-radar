"""PhD admission watch (group "phd"): PhD in CSE at all 23 IITs and IISc (the top 8 first),
for the owner's own space only. Titles below are real links from those pages (Dec 2026)."""

import json
import re

from conftest import TODAY

from radar import dashboard, pipeline
from radar.fetch import Response
from radar.models import Source
from radar.notify import format_alert
from radar.parsers import watch
from radar import phd as phd_mod
from radar.phd import file_words, is_phd_notice
from radar.sources import load_sources
from radar.store import Store

TOP = ("iit-madras", "iit-delhi", "iit-bombay", "iit-kanpur", "iit-kharagpur", "iit-roorkee",
       "iit-guwahati", "iit-hyderabad", "iisc")
OTHER_IITS = ("iit-bhu", "iit-ism", "iit-indore", "iit-bhubaneswar", "iit-gandhinagar", "iit-jodhpur",
              "iit-patna", "iit-ropar", "iit-mandi", "iit-palakkad", "iit-tirupati", "iit-bhilai", "iit-goa",
              "iit-jammu", "iit-dharwad")
ALL = TOP + OTHER_IITS


def test_every_top_institute_is_watched_as_a_phd_page():
    phd = [s for s in load_sources() if s.group == "phd"]
    for inst in ALL:
        assert any(s.id == f"phd-{inst}" for s in phd), inst
    assert {phd_mod.institute_of(s.id) for s in phd} == set(ALL)   # every page belongs to one of them
    for s in phd:
        assert not s.filter_jobs and s.alert_only and s.churn_limit >= 100, s.id
        assert s.id.startswith("phd-") and not s.every_hours   # every run, full timeout: IITG/IIT KGP are slow
    assert next(s for s in phd if s.id == "phd-iit-roorkee").onclick_links


def test_phd_cse_notices_alert():
    for title, desc, url in (
            ("Status of Result for Ph.D. Spring Semester 2026-2027", "", "https://acad.iitb.ac.in/phd-2026-2027-spring-semester-result-status"),
            ("Status of Shortlisted Candidates for Ph.D. Spring Semester 2026-2027", "", "https://acad.iitb.ac.in/phd-2026-spring-semester-written-test-interview-status"),
            ("Sanctioned Intake", "", "https://acad.iitb.ac.in/sites/default/files/PhD.Sanctioned.pdf"),
            ("Notification", "", "https://iitg.ac.in/acad/admission/pg_admission/Dec_2026/PhD_Admission_Dec_2026.pdf"),
            ("Selection Schedule", "", "https://iitg.ac.in/acad/admission/pg_admission/Dec_2026/Selection_Schedule_Dec_2026.pdf"),
            ("Seat Matrix", "", "https://iitg.ac.in/acad/admission/pg_admission/Dec_2026/Seat_Matrix_Dec_2026.pdf"),
            ("Application Portal", "Result for admission into the Phd programme in the Department of Computer Science "
             "and Engineering for December 2026 has been announced.", "https://www.iitg.ac.in/admission"),
            ("View Brochure", "Computer Science & Engineering (CSE) Rameshwar Pratap View Brochure Closed",
             "https://iith.ac.in/assets/files/brochures/jan_2027/phd/cse-phd-brochure-january-2027.pdf"),
            ("Shortlisted Candidates for Research Admissions – 2026", "", "https://www.csa.iisc.ac.in/shortlisted-candidates-for-research-admissions-2026/"),
            ("Admission Brochure (Jan 2027)", "", "https://research.iitm.ac.in/documents/Admission Brochure JAN 2027_V1.pdf"),
            ("Academic Unit wise shortlisting criteria for Ph.D. and M.S. (R) Programmes for admission to 2nd Semester 2026-27", "", "https://academics.iitd.ac.in/pg-admissions/"),
            ("Ph.D. Admission for Spring Semester 2026-27 – Information Brochure", "", "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Phd._brochure__FINAL_S26.pdf"),
            ("Corrigendum-1 to the Mid-year Admission Notice for Ph.D. Programmes for the Academic Year 2026-27", "", "https://www.iisc.ac.in/wp-content/uploads/2026/09/CORRIGENDUM-MID-2026-revised.pdf"),
            ("Ph.D. Admission for Spring Semester 2026-27 – Computer Sc. & Engineering", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Result/CSED_List02.pdf"),
            ("Ph.D. Admission for Autumn Semester 2026-27 – Mehta Family School of Data Science and Artificial Intelligence", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Autumn%202026/MFS.pdf"),
            ("Ph.D. Admission for Autumn Semester 2026-27 – Notification regarding extension in last date for submission of online application", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Autumn%202026/Extension_Ph.D._A_2026.pdf"),
            ("View Brochure", "Artificial Intelligence (AI) Dr. Karthik P N View Brochure Closed",
             "https://iith.ac.in/assets/files/brochures/jan_2027/phd/ai-phd-brochure-january-2027.pdf"),
            ("21 Nov 2026: The list of candidates shortlisted for the 1st round interview is released.", "",
             "https://cse.iith.ac.in/assets/pdf/Phd-1st-round-2026.pdf"),
    ):
        assert is_phd_notice(title, desc, url), title


def test_menus_other_programmes_and_departments_stay_quiet():
    for title, desc, url in (
            ("MBA Admission July 2027", "", "https://iitg.ac.in/acad/admission/pg_admission/Jul_2027/MBA_Admission_Jul_27.pdf"),
            ("PhD Admission January 2027 (Foreign Nationals only)", "", "https://iitg.ac.in/acad/admission/pdfs/Notification_PhD_Admission_Jan_2027_FR.pdf"),
            ("View Brochure", "Chemistry (CY) Dr. Krishna Gavvala View Brochure Closed",
             "https://iith.ac.in/assets/files/brochures/jan_2027/phd/cy-phd-brochure-january-2027.pdf"),
            ("List of Hostel Accomodation for PhD Programme, December 2026 in the Department of Bioscience and Bioengineering. Click Here",
             "", "https://iitg.ac.in/acad/admission/pdfs/Hostel_Accomodation_for_PhD_BSBE.pdf"),
            ("Post Doctoral Fellow", "", "https://www.cse.iitm.ac.in/join_us_postdoc.php"),
            ("Hiring Announcement: Research Assistants or Pre-Doctoral Fellows at IISc!", "", "https://www.csa.iisc.ac.in/hiring-announcement/"),
            ("Programming Test for MTech (CSE) Admissions", "", "https://www.csa.iisc.ac.in/programming-test-for-mtech-cse-admissions/"),
            ("Disciplines", "", "https://iitg.ac.in/acad/admission/doctoral/disciplines.php/#phd"),
            ("Ph.D. Life Cycle", "", "https://acad.iitb.ac.in/sites/default/files/Ph.D.%20Life%20Cycle%20.pdf"),
            ("Admission FAQs", "", "https://acad.iitb.ac.in/sites/default/files/FAQ2025Ph.D.pdf"),
            ("Application for Admission to Ph.D. Programme [Working Professionals]: Apply Online", "", "https://erp.iitkgp.ac.in/IITKGPApplications/index?admiss_ch=44"),
            ("PhD Admission under Extensive Professional Experience Scheme – Information Brochure", "", "https://iitr.ac.in/x/EPE.pdf"),
            ("M.Tech. and M.Des.", "", "https://www.iisc.ac.in/admissions/m-tech-m-des/"),
            # menus: they say admission but name no notice or round
            ("Admissions", "", "https://www.iisc.ac.in/admissions/"),
            ("Online Admissions Portal", "", "https://admissions.iisc.ac.in/"),
            ("Ph.D. and PG Programmes admission", "", "https://ecampus.iitd.ac.in/PGADM/"),
            ("Contact_Details_regarding_PG_Ph.D._admissions_2026_27_Spring Semester", "", "https://acad.iitb.ac.in/x/Contact.pdf"),
            ("Time Table for Aug – Dec 2026 Sem", "", "https://www.csa.iisc.ac.in/time-table-for-aug-dec-2026-sem/"),
            # IIT Roorkee / IIT Hyderabad: one row per department, centre or school
            ("Ph.D. Admission for Spring Semester 2026-27 – Centre for Space Science and Technology", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Result/CSST_List1.pdf"),
            ("Ph.D. Admission for Spring Semester 2026-27 – Applied Mathematics & Scientific Computing", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Result/AMSC_List01.pdf"),
            ("Ph.D. Admission for Spring Semester 2026-27 – Paper and Packaging Technology", "",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Result/Paper_List01.pdf"),
            ("View Brochure", "Greenko School of Sustainability (GSS) Venkata Rao Kotagiri View Brochure Closed",
             "https://iith.ac.in/assets/files/brochures/jan_2027/phd/gss-phd-brochure-january-2027.pdf"),
            ("View Brochure", "Engineering Science (ES) Dr. Nagarajan Ganapathy View Brochure Closed",
             "https://iith.ac.in/assets/files/brochures/jan_2027/phd/es-phd-brochure-january-2027.pdf"),
    ):
        assert not is_phd_notice(title, desc, url), title


def test_file_words():
    assert file_words("https://x/a/PhD_Admission_Dec_2026.pdf") == "PhD Admission Dec 2026 pdf"
    assert file_words("https://x/Admission%20Brochure%20JAN%202027_V1.pdf").startswith("Admission Brochure JAN 2027")


def test_roorkee_onclick_rows_become_notices_named_by_their_heading():
    page = """<div class="ui full-width-container blue-grey"><div class="ui title-bar">
      <div class="ui sub-heading "> Ph.D. Admission for Spring Semester 2026-27 </div>
      <div class="ui link"><a href="#" class="link-content"> </a></div></div>
      <div class="ui bulleted-list">
        <div class="listItem" onclick="{window.location = 'https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Phd._brochure__FINAL_S26.pdf'}">
          <div class="ui intro-text "> Information Brochure </div></div>
        <div class="listItem" onclick="{window.location = 'https://admission.iitr.ac.in/'}">
          <div class="ui intro-text "> Apply Online / Login {Last date October 20, 2026 (11:59 p.m.)} </div></div>
      </div></div>"""
    src = Source(id="phd-iit-roorkee", name="IITR", kind="watch", url="https://iitr.ac.in/Academics/x.html",
                 group="phd", onclick_links=True, sections=".full-width-container", section_title=".sub-heading")
    items = watch.parse(page, src.url, src).items
    titles = {i.url: i.title for i in items}
    brochure = "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Phd._brochure__FINAL_S26.pdf"
    assert titles[brochure] == "Ph.D. Admission for Spring Semester 2026-27 – Information Brochure"
    assert "https://admission.iitr.ac.in/" in titles
    plain = Source(id="x", name="x", kind="watch", url=src.url)
    assert not watch.parse(page, src.url, plain).items      # opt-in: other pages unchanged


def _run(monkeypatch, tmp_path, pages):
    src = Source(id="phd-iit-guwahati", name="IIT Guwahati – PG/PhD admissions", kind="watch",
                 url="https://iitg.ac.in/acad/admission/", state="IN", group="phd",
                 filter_jobs=False, alert_only=True, churn_limit=100)
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "p.db")
    for page in pages:
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text=f"<ul>{page}</ul>") for u in urls})
        stats = pipeline.run(opts)
    return stats, Store(tmp_path / "p.db")


def test_new_phd_round_alerts_while_mba_and_menus_stay_quiet(monkeypatch, tmp_path):
    menu = '<li><a href="/acad/admission/doctoral/eligibility.php">Eligibility</a></li>'
    new = ('<li><a href="/acad/admission/pg_admission/Jul_2027/PhD_Admission_Jul_2027.pdf">Notification</a></li>'
           '<li><a href="/acad/admission/pg_admission/Jul_2027/MBA_Admission_Jul_27.pdf">MBA Admission July 2027</a></li>'
           '<li><a href="/acad/admission/brochure-5-years.pdf">PhD admission brochure: 5 years of BS-MS accepted</a></li>')
    stats, store = _run(monkeypatch, tmp_path, [menu, menu + new])
    rows = {r["title"]: r for r in store.db.execute("SELECT * FROM items WHERE baseline=0")}
    assert rows["Notification"]["tier"] == "A" and rows["Notification"]["kind"] == "new"
    assert json.loads(rows["Notification"]["reasons"]) == ["PhD admission notice (CSE or institute-wide)"]
    assert rows["MBA Admission July 2027"]["tier"] == "C"
    assert rows["PhD admission brochure: 5 years of BS-MS accepted"]["tier"] == "A"   # no "3+ years" veto here
    assert stats["alerts"] == 2
    text = format_alert(rows["Notification"], store.source_of("phd-iit-guwahati"), TODAY)
    assert text.startswith("🎓 <b>PhD ADMISSION</b>")


def test_phd_notices_fill_the_owners_tab_and_stay_out_of_the_public_space(monkeypatch, tmp_path):
    page = '<li><a href="/acad/admission/pg_admission/Jul_2027/PhD_Admission_Jul_2027.pdf">Notification</a></li>'
    _stats, store = _run(monkeypatch, tmp_path, ["<li>none</li>", page])
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    monkeypatch.setattr(dashboard, "_tracked", lambda: {})
    dashboard.build(store, tmp_path / "site")

    def data(path):
        html = path.read_text(encoding="utf-8")
        return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))
    mine = data(tmp_path / "site" / "me" / "index.html")
    assert [(i["title"], i["area"]) for i in mine["items"]] == [("Notification", "PhD admissions")]
    assert {w["name"] for w in mine["phd_calendar"]} >= {"IIT Bombay", "IISc Bangalore", "IIT Kharagpur"}
    public = data(tmp_path / "site" / "index.html")
    assert public["items"] == [] and "phd_calendar" not in public


# ---- when the forms open (sources/phd_calendar.yaml) ----------------------------------

from datetime import date  # noqa: E402

from radar import digest, phd  # noqa: E402


class _Meta(dict):
    def get_meta(self, k):
        return self.get(k)

    def set_meta(self, k, v):
        self[k] = v


def test_calendar_covers_every_institute_with_two_rounds_or_rolling():
    cal = phd.load_calendar()
    assert {i["key"] for i in cal} == set(ALL)
    for inst in cal:
        assert inst.get("rolling") or len(inst["cycles"]) == 2, inst["key"]
        for c in inst["cycles"]:
            phd.next_window(c, date(2026, 12, 22))         # dates parse
            assert c["month"] in (1, 7, 8, 12)


def test_window_across_new_year_and_next_round():
    delhi = {"intake": "July", "month": 7, "opens": "12-01", "closes": "04-30", "exact": True}
    assert phd.next_window(delhi, date(2026, 12, 22)) == (date(2026, 12, 1), date(2027, 4, 30), date(2027, 7, 1))
    assert phd.next_window(delhi, date(2027, 2, 1))[1] == date(2027, 4, 30)          # still that window
    bombay = {"intake": "January", "month": 1, "opens": "09-16", "closes": "10-17", "exact": True}
    assert phd.next_window(bombay, date(2026, 12, 22)) == (date(2027, 9, 16), date(2027, 10, 17), date(2028, 1, 1))


def test_panel_lists_open_windows_first_and_prefers_a_notice_deadline():
    rows = phd.windows(date(2026, 12, 22), {"iit-delhi": "2027-01-31"})
    # open now (by closing date): IIT Jodhpur's July cut-off 20 Apr, IIT Delhi's 30 Apr
    assert [(r["name"], r["status"]) for r in rows[:2]] == [("IIT Jodhpur", "open"), ("IIT Delhi", "open")]
    delhi = rows[1]
    assert delhi["notice_deadline"] == "2027-01-31" and delhi["intake"] == "July 2027 intake"
    assert {r["name"] for r in rows if r["status"] == "rolling"} == {"IIT Kharagpur", "IIT (ISM) Dhanbad", "IIT Bhubaneswar"}
    assert all(r["status"] == "rolling" for r in rows[-3:])
    upcoming = [r for r in rows if r["status"] == "upcoming"]
    assert [r["opens"] for r in upcoming] == sorted(r["opens"] for r in upcoming)
    assert next(r for r in rows if r["name"] == "IIT Bombay")["window"] == "25 Mar 2027 – 10 Apr 2027"
    assert next(r for r in rows if r["name"] == "IIT Kanpur")["window"].startswith("around ")


def test_heads_up_three_weeks_before_on_opening_and_before_closing_once_each():
    cal = [{"key": "iit-bombay", "name": "IIT Bombay", "portal": "https://acad.iitb.ac.in/admissions/research",
            "cycles": [{"intake": "July (Autumn semester)", "month": 7, "opens": "03-25", "closes": "04-10", "exact": True}]}]
    meta = _Meta()
    said = {d: phd.heads_up(meta, d, cal) for d in (date(2027, 3, 1), date(2027, 3, 4), date(2027, 3, 5),
                                                   date(2027, 3, 25), date(2027, 3, 26), date(2027, 4, 4), date(2027, 4, 5))}
    assert said[date(2027, 3, 1)] == []                                   # 24 days out: too early
    assert "forms usually open 25 Mar 2027 (in 21 days)" in said[date(2027, 3, 4)][0]
    assert said[date(2027, 3, 5)] == [] and said[date(2027, 3, 26)] == [] and said[date(2027, 4, 5)] == []
    assert "usually open now" in said[date(2027, 3, 25)][0]
    assert "usually closes 10 Apr 2027 (in 6 days)" in said[date(2027, 4, 4)][0]


def test_first_digest_mid_window_sends_only_the_latest_stage():
    cal = [{"key": "iisc", "name": "IISc", "cycles": [
        {"intake": "August", "month": 8, "opens": "03-01", "closes": "03-31", "exact": False}]}]
    meta = _Meta()
    lines = phd.heads_up(meta, date(2027, 3, 27), cal)
    assert len(lines) == 1 and "usually closes around 31 Mar 2027" in lines[0]
    assert phd.heads_up(meta, date(2027, 3, 28), cal) == []


def test_digest_carries_the_windows(tmp_path):
    store = Store(tmp_path / "d.db")
    text, _ = digest.build(store, date(2026, 12, 22))
    assert "PhD application windows" in text and "IIT Delhi" in text
    assert "PhD application windows" not in digest.build(store, date(2026, 12, 22))[0]   # once


def test_institute_of_source():
    assert phd.institute_of("phd-iit-bombay-cse") == "iit-bombay"
    assert phd.institute_of("phd-iisc-csa") == "iisc"
    assert phd.institute_of("iit-bombay-careers") is None


# ---- only what he can act on: new rounds and open windows ---------------------------

def test_shortlists_and_results_count_only_for_rounds_he_applied_to():
    for title, desc, url in (
            ("Shortlisted Candidates for Mid-Year Research Admissions – 2024", "", "https://www.csa.iisc.ac.in/shortlisted-candidates-for-research-admissions-2024/"),
            ("Results of 2025 Research Interviews", "", "https://www.csa.iisc.ac.in/results-of-2025-research-interviews/"),
            ("Status of Shortlisted Candidates for Ph.D. Spring Semester 2026-2027", "", "https://acad.iitb.ac.in/phd-2026-spring-semester-written-test-interview-status"),
            ("Application Portal", "Result for admission into the Phd programme in the Department of Computer Science and "
             "Engineering for December 2026 has been announced.", "https://www.iitg.ac.in/admission/"),
            ("Ph.D. Admission for Spring Semester 2026-27 – Computer Sc. & Engineering", "Computer Sc. & Engineering",
             "https://iitr.ac.in/Academics/static/Admission/PhD/Spring%202026/Result/CSED_List02.pdf"),
            ("Corrigendum-1", "Corrigendum-1 to the Cutoff Report for Research Programmes- PhD (Updated on 03.11.2026)",
             "https://www.iisc.ac.in/wp-content/uploads/2026/11/Corrigendum-1-3112026.pdf"),
    ):
        assert phd.is_outcome(title, desc, url), title
    for title, desc, url in (
            ("Notification", "", "https://iitg.ac.in/acad/admission/pg_admission/Jul_2027/PhD_Admission_Jul_2027.pdf"),
            ("Admission Brochure (Jan 2027)", "", "https://research.iitm.ac.in/documents/Admission Brochure JAN 2027_V1.pdf"),
            ("Seat Matrix", "", "https://iitg.ac.in/acad/admission/pg_admission/Dec_2026/Seat_Matrix_Dec_2026.pdf"),
            ("Ph.D. Admission for Autumn Semester 2026-27 – Notification regarding extension in last date for submission of online application",
             "", "https://iitr.ac.in/Academics/static/Admission/PhD/Autumn%202026/Extension_Ph.D._A_2026.pdf"),
            ("Academic Unit wise shortlisting criteria for Ph.D. and M.S. (R) Programmes for admission to 2nd Semester 2026-27", "",
             "https://academics.iitd.ac.in/pg-admissions/"),
    ):
        assert not phd.is_outcome(title, desc, url), title


_ROUND = '<li><a href="/acad/admission/pg_admission/Jul_2027/PhD_Admission_Jul_2027.pdf">Notification</a></li>'
_SHORTLIST = '<li><a href="/acad/admission/pg_admission/Jul_2027/Shortlisted_PhD_Jul_2027.pdf">Shortlisted candidates for PhD July 2027</a></li>'


def test_a_new_shortlist_stays_quiet_unless_the_round_is_tracked(monkeypatch, tmp_path):
    stats, store = _run(monkeypatch, tmp_path, ["<li>none</li>", _ROUND + _SHORTLIST])
    rows = {r["title"]: r for r in store.db.execute("SELECT * FROM items WHERE baseline=0")}
    assert rows["Notification"]["tier"] == "A" and stats["alerts"] == 1
    short = rows["Shortlisted candidates for PhD July 2027"]
    assert short["tier"] == "C" and "haven't applied" in short["reasons"]


def test_once_he_applies_its_shortlist_alerts_as_his_application(monkeypatch, tmp_path):
    src = Source(id="phd-iit-guwahati", name="IIT Guwahati – PG/PhD admissions", kind="watch",
                 url="https://iitg.ac.in/acad/admission/", state="IN", group="phd",
                 filter_jobs=False, alert_only=True, churn_limit=100, track="IIT Guwahati PhD July 2027")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [src])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "t.db")
    for page in ("<li>none</li>", _SHORTLIST):
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text=f"<ul>{page}</ul>") for u in urls})
        stats = pipeline.run(opts)
    row = Store(tmp_path / "t.db").db.execute("SELECT * FROM items WHERE baseline=0").fetchone()
    assert row["tier"] == "A" and "your application: IIT Guwahati PhD July 2027" in row["reasons"] and stats["alerts"] == 1


def test_tab_leaves_out_old_notices_and_keeps_new_or_open_ones(tmp_path):
    from radar.classify import Verdict
    from radar.models import Item
    store = Store(tmp_path / "s.db")
    src = Source(id="phd-iisc-csa", name="IISc CSA", kind="watch", url="https://www.csa.iisc.ac.in/announcements/", group="phd")
    store.sync_source(src)

    def add(title, baseline, first_seen, deadline=None):
        rid = store.insert_item(Item(source_id=src.id, title=title, url=f"https://x/{len(title)}", notice_url=src.url,
                                     end_date=deadline), baseline=baseline)
        store.save_verdict(rid, Verdict("new", "A", [], ["PhD admission notice"], deadline))
        store.db.execute("UPDATE items SET first_seen=?, last_seen=? WHERE id=?", (first_seen, "2026-12-22T10:00", rid))
    add("Shortlisted Candidates for Mid-Year Research Admissions – 2024", True, "2026-12-22T10:00")   # was on the page
    add("Mid-year PhD admission notice 2027 (last date 30 Jan)", True, "2026-12-22T10:00", "2027-01-30")  # on the page, still open
    add("PhD admission notice July 2027", False, "2026-12-20T10:00")                                   # new
    add("PhD admission brochure January 2026", False, "2026-10-01T10:00")                               # new back then, gone stale
    store.commit()
    shown = {r["title"] for r in store.dashboard_rows("2026-08-24", "2026-12-22")}
    assert shown == {"Mid-year PhD admission notice 2027 (last date 30 Jan)", "PhD admission notice July 2027"}


# ---- the other 15 IITs (22 Dec 2026) ---------------------------------------------------

def test_new_rounds_at_the_other_iits_alert():
    for title, desc, url in (
            ("Advt. for Regular PhD Admission for Jan 2027, AY 2026-27 in the Department of Computer Science & Engineering",
             "", "https://www.iitrpr.ac.in/api/admission-file/BrochureOct2026-CSE.docx_.pdf"),
            ("PhD Admission – January 2027 (Spring Semester, AY-2026-27)", "",
             "https://academics.iitp.ac.in/index.php?option=com_content&view=article&layout=edit&id=125&Itemid=223"),
            ("Admission prospectus for Ph.D. program", "",
             "https://iitgoa.ac.in/wp-content/uploads/Admissions-Prospectus-PhD-Spring-semester-2026-27.docx-1.pdf"),
            ("Notification for MS by Research & PhD Admissions - January 2027", "",
             "https://iitpkd.ac.in/notifications/notification-ms-research-phd-admissions-january-2027"),
            ("Application Portal for Admission to PhD 2026-27 W Programme", "",
             "https://www.iitbhilai.ac.in/index.php?pid=adm_phd_new"),
            ("Detailed advertisement Application Form", "",
             "https://iitjammu.ac.in/pdf/program/phd/2026/IITJMUAcad2026PhD892_updated.pdf"),
            ("Computer Science and Engineering View Website Click here for Advertisement 8th May, 2026", "",
             "https://academic.iiti.ac.in/phd_advertisement/2026/qtr2-2/cse/PhD_Adv_for_CSE_Autumn_2026_2027_TA_8may.pdf"),
            ("Advertisement for the post of Full Time & Part-Time PhD under Visvesvaraya Ph.D. Scheme for Electronics and IT",
             "", "http://iitmandi.ac.in/pdf/admissions/Adv_Reg&PT.pdf"),
            ("PG Admission 2026-27 Even Semester", "", "https://pgadmission.iitbhu.ac.in/"),
    ):
        assert is_phd_notice(title, desc, url), title
        assert not phd_mod.is_outcome(title, desc, url), title


def test_scholars_rules_loans_other_programmes_and_part_time_stay_quiet():
    for title, url in (
            ("The PhD Viva-Voce examination for the award of the Ph.D. Degree to Mr. A. B.",
             "https://www.iitism.ac.in/storage/notice-documents/notice_6b24d.pdf"),
            ("Submission of Application Form for changing the registration from Postgraduate program to Integrated PG-Ph.D.",
             "https://www.iitism.ac.in/storage/notice-documents/notice_6b28f.pdf"),
            ("PG", "https://academic.iiti.ac.in/2026/pg/2025-July-PG-PhD-Rules+Regulations Dated 21.08.2026.pdf"),
            ("• ITEP Spot Round Admission Notice 2026-2027", "https://www.iitbbs.ac.in/index.php/itep-spot-round-admission-notice-2026-2027/"),
            ("• Freshers Portal 2026 Now Open[B.Tech | M.Tech | M.Sc. | MS(R) | ITEP[B.Sc-B.Ed.]]",
             "https://www.iitbbs.ac.in/index.php/freshers-portal-2026-now-openb-tech/"),
            ("• Notice Regarding Admission into MS.R Programme Spring Session: 2026-27 [Last Date:10-Nov-2026]",
             "https://www.iitbbs.ac.in/index.php/notice-regarding-admission-into-ms-r-programme-spring-session-2026-27/"),
            ("PM VIDYALAXMI scheme (CANARA BANK) for the upcoming admissions for FY 2025-26",
             "https://academics.iitp.ac.in/index.php?option=com_content&view=article&id=107&Itemid=255"),
            ("M. Tech. by Research Ordinances and Regulations",
             "https://academics.iitp.ac.in/images/regulation/M.Tech_by_Research_Ordinance_2020.pdf"),
            ("Advt. for Phd Admissions (Part-Time) under Visvesvaraya Scheme in CSE Department for Sem II, AY 2026-2027",
             "https://www.iitrpr.ac.in/api/admission-file/PhD(Part-Time)_CSE_IITRopar_Visvesvaraya-Scheme_2026-2027.pdf"),
            ("Old Ph.D. Admission cycle", "https://iitgoa.ac.in/old-ph-d-admissions/"),
            ("Previous Advertisements", "https://www.iitrpr.ac.in/phd-archive"),
            ("· Undertaking letter (For candidates who are offered admission) - Format for letter of undertaking (Form-VII)",
             "https://pgadmission.iitbhu.ac.in/static/doc/Form-VII.pdf"),
    ):
        assert not is_phd_notice(title, "", url), title


def test_a_shortlist_filed_under_the_advert_row_is_an_outcome():
    advert = "Advt. for PhD Admission for Dec, 2026 Cycle-IV, AY 2026-27 in the School of Artificial Intelligence & Data Engineering"
    assert phd_mod.is_outcome(advert, "", "https://www.iitrpr.ac.in/api/admission-file/PhD_Cycle-4_SAIDE Provisional List.pdf")
    assert phd_mod.is_outcome(advert, "", "https://www.iitrpr.ac.in/api/admission-file/Final Result_Web_PhD Regular_C3_AY_2026-27.pdf")
    assert not phd_mod.is_outcome(advert, "", "https://www.iitrpr.ac.in/api/admission-file/sAIDE 2026-December PhD Admissions Brochure.docx_.pdf")
    assert phd_mod.is_outcome("Selection list", "", "https://iitjammu.ac.in/pdf/program/phd/2026/selected/PhD Advt DiP_Selection List.pdf")


def test_mandi_skips_other_schools_calls():
    mandi = next(s for s in load_sources() if s.id == "phd-iit-mandi")
    rule = pipeline.AlertRule.of(mandi)
    def row(title, url):
        return {"title": title, "description": "", "url": url}
    assert not rule.matches(row("Advertisement for Ph.D. Admission in SMSS for EVEN semester AY 2026-27 (Jan- 2027).",
                                "http://iitmandi.ac.in/pdf/admissions/Advt_PhD_SMSS_2026_27.pdf"))
    assert not rule.matches(row("Call for Applications (Even Semester, January 2027) | Programs Offered: M.Tech. (by Research)",
                                "http://iitmandi.ac.in/pdf/admissions/IKSMHA_advt_semester_2027.pdf"))
    assert rule.matches(row("Round II:Call for M. Tech (by Research) / Ph.D. /Dual Degree Program (Jan-May, 2027) at School "
                            "of Computing and Electrical Engineering", "http://iitmandi.ac.in/pdf/admissions/scee.pdf"))
    assert rule.matches(row("Call for M. Tech (by Research) / Ph.D. / Dual Degree Program (January 2027) at Centre for "
                            "Artificial Intelligence and Robotics", "http://iitmandi.ac.in/pdf/admissions/M.Tech_R_PhD_Admissions_CAIR.pdf"))


def test_bhilai_round_keeps_its_url_but_its_text_names_the_new_round():
    src = Source(id="phd-iit-bhilai", name="IIT Bhilai", kind="watch", url="https://www.iitbhilai.ac.in/",
                 group="phd", key_by_text=True)
    def keys(text):
        page = f'<ul><li><a href="index.php?pid=adm_phd_new">{text}</a></li></ul>'
        return {i.key for i in watch.parse(page, src.url, src).items}
    old = keys("Application Portal for Admission to PhD 2026-27 W Programme")
    assert old == keys("Application Portal for Admission to PhD 2026-27 W Programme")
    assert old != keys("Application Portal for Admission to PhD 2027-28 M Programme")
    plain = Source(id="x", name="x", kind="watch", url=src.url)
    page = '<ul><li><a href="index.php?pid=adm_phd_new">Application Portal for Admission to PhD</a></li></ul>'
    assert [i.key for i in watch.parse(page, src.url, plain).items] == ["https://www.iitbhilai.ac.in/index.php?pid=adm_phd_new"]


def test_a_shared_homepage_keeps_job_adverts_for_the_job_source(monkeypatch, tmp_path):
    """IIT ISM's homepage is read by its job source and by the PhD watch: the PhD watch keeps
    only PhD notices, so a new job advert there is still new to the job source."""
    url = "https://www.iitism.ac.in/"
    jobs = Source(id="iit-ism-dhanbad", name="IIT ISM Dhanbad", kind="watch", url=url, state="IN",
                  group="academic", filter_jobs=True)
    phd_src = Source(id="phd-iit-ism", name="IIT (ISM) Dhanbad – notices (PhD only)", kind="watch", url=url,
                     state="IN", group="phd", alert_only=True, churn_limit=100, phd_only=True)
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, **kw: [phd_src, jobs])
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    opts = pipeline.RunOptions(dry_run=True, read_docs=False, build_site=False, db_path=tmp_path / "s.db")
    new = ('<li><a href="/storage/notice-documents/advt_421.pdf">Recruitment of Junior Assistant (Advt. No. 421)</a></li>'
           '<li><a href="/storage/notice-documents/phd_winter_2027.pdf">Admission to Ph.D. programme for Winter Semester 2027</a></li>')
    for page in ("<li>none</li>", new):
        monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
            u: Response(u, True, 200, text=f"<ul>{page}</ul>") for u in urls})
        pipeline.run(opts)
    rows = {r["title"]: r for r in Store(tmp_path / "s.db").db.execute("SELECT * FROM items WHERE baseline=0")}
    assert rows["Recruitment of Junior Assistant (Advt. No. 421)"]["source_id"] == "iit-ism-dhanbad"
    phd_row = rows["Admission to Ph.D. programme for Winter Semester 2027"]
    assert phd_row["source_id"] == "phd-iit-ism" and phd_row["tier"] == "A"
