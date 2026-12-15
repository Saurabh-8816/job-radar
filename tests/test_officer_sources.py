"""Employers that hire MCAs as regular IT officers: page layouts and the shared instant-alert rule."""

import re

import yaml

from radar.models import Source
from radar.parsers import watch
from radar.sources import _watch_source, load_sources

IDS = {"exim-bank", "sidbi-careers", "securities-and-exchange-board-of-india-sebi",
       "insurance-regulatory-and-development-authority-irda", "ifsca-careers", "nic-recruitment",
       "coal-india-jobs", "hpcl-jobs", "gail-careers", "national-insurance-recruitment",
       "new-india-assurance-co-ltd", "united-india-insurance-company-limited",
       "oriental-insurance-careers", "general-insurance-corporation-of-india-gic", "aic-careers"}


def _entries():
    return {w["id"]: w for w in yaml.safe_load(open("sources/watch_pages.yaml", encoding="utf-8"))}


def test_every_employer_is_checked_each_run_with_the_shared_rule():
    live = {s.id: s for s in load_sources()}
    assert IDS <= set(live)
    assert len({live[i].alert_on for i in IDS}) == 1 and live["exim-bank"].alert_on
    assert all(live[i].every_hours == 0 for i in IDS)      # the bulk-list copies wait 6 hours
    for replaced in ("international-financial-services-centres-authority", "gail", "coal-india",
                     "small-industries-development-bank-of-india-sidbi", "oriental-insurance-company-limited-oicl"):
        assert replaced not in live


def test_officer_rule():
    rule = re.compile(_entries()["exim-bank"]["alert_on"], re.I)
    for title in (
            "ADDENDUM (3) TO ADVERTISEMENT NO. HRM/MT/M/2026-27/05",
            "Online Application Form for Advertisement No: HRM/ MT/M/2026-27/05 for Recruitment of Management Trainees and Managers",
            "SIDBI invites Applications for Recruitment of Officers in Grade ‘A’ and Grade ‘B’ – General and Specialist Stream – 2026-27",
            "Addendum - Recruitment of Officer Grade A (Assistant Manager) 2025",
            "अधिसूचना - सहायक प्रबंधक भर्ती 2024 / Notification - Assistant Manager Recruitment 2024",
            "Recruitment of Management Trainee through Computer Based Test (CBT-26)",
            "Recruitment of Officers 2026-27 – Detailed Advertisement (pdf attached)",
            "CAREER OPPORTUNITIES AS EXECUTIVE TRAINEE - 2023 – Detailed Advertisement PDF (296 KB)",
            "DETAILED ADVERTISEMENT - RECRUITMENT OF 321 ADMINISTRATIVE OFFICERS (SCALE - I)(GENERALISTS & SPECIALISTS) 2026-27 901.88 KB",
            "ADDENDUM - Degree Specialisation AO DR RE 2025",
            "Extension of last date for online registration",
            "To apply online for the post of Scientific/Technical Assistant-A"):
        assert rule.search(title), title
    for title in (
            "Recommendations of Selection-cum-DPC Board for the posts of General Manager in Security discipline in E-8 grade",
            "RECRUITMENT OF EXPERIENCED PROFESSIONALS IN E-8 GRADE THROUGH LATERAL ENTRY",
            "Recruitment of Management Trainee based on GATE-2027 Score",
            "CAREER OPPORTUNITIES IN LEGAL DISCIPLINE – Detailed Advertisement",
            "ENGAGEMENT OF FACTORY MEDICAL OFFICER ON CONTRACT BASIS – Detailed Advertisement",
            "Recruitment of Officers 2026-27 – Selection Methodology for Recruitment of Officers",
            "Recruitment of Officers 2026-27 – Detailed Advertisement (pdf attached) (Content is in Hindi)",
            "Notice - Cut-Off Marks for Phase II Examination (Recruitment of 266 AOs 2024-25) 207.94 KB",
            "List of Roll numbers of provisionally shortlisted candidates for Tier–II Mains examination -- Recruitment of Administrative Officers (Scale I)",
            "SYLLABUS FOR THE POSTS OF MANAGEMENT TRAINEES & MANAGERS UNDER ADVERTISEMENT NO. HRM/MT/M/2026-27/05",
            "Engagement of Actuarial Apprentices ADDENDUM - ENGAGEMENT OF ACTUARIAL APPRENTICES.pdf",
            "Notice Inviting Applications For Empanelment Of Surveyors (PDF, English)",
            "Advertisement for the Selection for the post for Director (Marketing), HPCL, a scheduled 'A' CPSE"):
        assert not rule.search(title), title


def test_gail_card_names_the_post_and_gives_the_last_date():
    page = """<header><a href="/home.html">Careers</a></header>
    <div id="tabDisplayArea"><div class="vacancy-card"><div class="vacancy-info">
      <h3>CAREER OPPORTUNITIES IN VARIOUS DISCIPLINES</h3><p>ADVERTISEMENT NO.: GAIL/OPEN/MISC/1/2026</p>
      <a class="application-btn" href="careers/currentOpnning/advt.pdf">Detailed Advertisement</a>
      <a class="application-btn" href="careers/currentOpnning/corr.pdf">Corrigendum</a>
      <p>Post Date: 12.12.2026</p><p>Last Date: 05.01.2027</p></div></div></div>
    <div id="tabDisplayAreaHindi"><a href="careers/currentOpnning/advt-hi.pdf">विज्ञापन</a></div>"""
    res = watch.parse(page, "https://gailonline.com/Vacancies.html", _watch_source(_entries()["gail-careers"]))
    assert [i.title for i in res.items] == [
        "CAREER OPPORTUNITIES IN VARIOUS DISCIPLINES – Detailed Advertisement",
        "CAREER OPPORTUNITIES IN VARIOUS DISCIPLINES – Corrigendum"]
    assert {i.end_date for i in res.items} == {"2027-01-05"}
    assert res.items[0].url == "https://gailonline.com/careers/currentOpnning/advt.pdf"


def test_table_end_date_is_ignored_when_it_is_not_the_last_date_to_apply():
    # SIDBI: applications closed on 11 Dec 2026, but the list showed "End Date 31/03/2027".
    page = """<table id="careerLIST"><tr><th>S. No.</th><th>Title</th><th>Start Date</th><th>End Date</th></tr>
    <tr><td>1</td><td><a href="/en/careers/careerdetails/officers-2026-27">Recruitment of Officers in Grade A</a></td>
    <td>21/11/2026</td><td>31/03/2027</td></tr></table>"""
    url = "https://www.sidbi.in/en/careers"
    item = watch.parse(page, url, _watch_source(_entries()["sidbi-careers"])).items[0]
    assert item.end_date is None and item.start_date == "2026-11-21"
    other = Source(id="x", name="X", kind="watch", url=url)
    assert watch.parse(page, url, other).items[0].end_date == "2027-03-31"


def test_every_nielit_centre_is_watched():
    """NIELIT HQ's list misses the centres' own walk-ins (Delhi, Lucknow, Patna…); each
    centre's list is the same React page with its own center= code."""
    centres = [s for s in load_sources() if s.id.startswith("nielit")]
    codes = {s.url.rsplit("center=", 1)[1] for s in centres}
    assert len(centres) == 49 and len(codes) == 49 and "HQ" in codes and "RAR" in codes
    assert all(s.render and s.render_wait == "tbody.recu-tr tr" and s.selector == "tbody.recu-tr" for s in centres)
    raipur = next(s for s in centres if s.url.endswith("center=RAR"))
    assert raipur.state == "CG" and raipur.every_hours == 6

