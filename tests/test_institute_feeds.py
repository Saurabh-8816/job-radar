"""IIT Delhi IRD, IIT Hyderabad careers portal and NIT Delhi announcement JSON feeds."""

import json
from datetime import date

from radar.models import Source
from radar.parsers import institute_feeds as feeds


def test_iitd_keeps_only_open_positions(monkeypatch):
    monkeypatch.setattr(feeds, "today_ist", lambda: date(2026, 12, 12))
    row = {"AdvtNo": "IITD-IRD-339-2026", "ProjectTitle": "Ammonia synthesis", "DeptCentre": "Department of Chemistry",
           "PIName": "B. Chakraborty", "WalkIn": "NO", "created_at": "2026-12-10T17:37:09.000Z",
           "FilePath": "uploadsProjectPositions/a b.pdf"}
    data = [{**row, "id": 1, "LastDate": "2025-03-26T00:00:00.000Z"}, {**row, "id": 2, "LastDate": "2026-12-24T00:00:00.000Z"}]
    src = Source(id="d", name="d", kind="iitd_projects", url="https://ird.iitd.ac.in/api/project-positions")
    item, = feeds.iitd(json.dumps(data), src.url, src).items
    assert item.key == "iitd-ird:2" and item.end_date == "2026-12-24"
    assert item.url == "https://ird.iitd.ac.in/api/uploadsProjectPositions/a%20b.pdf"
    assert item.notice_url == "https://ird.iitd.ac.in/current-openings" and "Chemistry" in item.title


def test_iith_contract_jobs():
    data = {"count": 1, "results": [{"id": 13, "title": "L1 Security Analyst", "departments": [{"name": "Computer Centre"}],
                                     "description": "<p>B.Tech / <b>MCA</b></p>", "start_date": "2026-04-29",
                                     "end_date": None, "job_type": "contract", "maximum_age": 35}]}
    src = Source(id="h", name="h", kind="iith_jobs", url="https://careers.iith.ac.in/api/v1/jobs/search/?format=json")
    result = feeds.iith(json.dumps(data), src.url, src)
    item, = result.items
    assert item.title == "L1 Security Analyst – Computer Centre" and item.url == "https://careers.iith.ac.in/jobs/13"
    assert result.texts[item.key] == ("B.Tech / MCA", "read") and "MCA" not in item.description
    assert feeds.iith("<html>", src.url, src).status == "unrecognized"



def test_nitd_keeps_only_recruitment_announcements():
    doc = {"documentTitle": "Advt. No. 13/2026", "documentURL": "/uploads/announcements/Recruitment/13_2026 Advt@nitdelhi1.pdf",
           "externalLink": None}
    data = {"success": True, "data": [
        {"_id": "a1", "announcementType": "Recruitment", "isArchived": False,
         "announcementTitle": "Advt. No. 13/2026 – Engagement of Assistant Professor(s) (Purely on Temporary Basis)",
         "websiteReleaseDate": "2026-10-17T18:30:00.000Z", "relatedDocuments": [doc]},
        {"_id": "t1", "announcementType": "Tenders", "isArchived": False, "announcementTitle": "Supply of chairs",
         "websiteReleaseDate": "2026-10-17T18:30:00.000Z", "relatedDocuments": []}]}
    src = Source(id="n", name="n", kind="nitd_announcements",
                 url="https://media.nitdelhi.ac.in/api/announcements?isArchived=false&limit=10000")
    item, = feeds.nitd(json.dumps(data), src.url, src).items
    assert item.key == "nitd:a1" and item.start_date == "2026-10-18"
    assert item.url == "https://media.nitdelhi.ac.in/uploads/announcements/Recruitment/13_2026%20Advt@nitdelhi1.pdf"
    assert item.notice_url == "https://nitdelhi.ac.in/" and "Assistant Professor" in item.title
    assert feeds.nitd("<html>", src.url, src).status == "unrecognized"


def test_kgp_faculty_rows_still_open(monkeypatch):
    monkeypatch.setattr(feeds, "today_ist", lambda: date(2026, 12, 23))
    row = ('<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td>'
           '<td><a class="advtbtn" href="javascript:void(0)"></a></td></tr>')
    html = ('<table id="advt_tab"><tbody>'
            + row.format(1, "[R/18/2026] Advertisement for the position of Professor of Practice", "Professor of Practice",
                         "07-12-2026", "08-02-2027")
            + row.format(2, "[R/02/2026] Special Recruitment Drive for Faculty Positions", "Professor", "01-01-2026", "28-02-2026")
            + "</tbody></table>")
    src = Source(id="k", name="k", kind="kgp_faculty", url="https://erp.iitkgp.ac.in/Jobs/auth/facapps.htm")
    item, = feeds.kgp_faculty(html, src.url, src).items
    assert item.title.endswith("– Professor of Practice") and item.end_date == "2027-02-08"
    assert item.start_date == "2026-12-07" and item.key == "kgp-fac:[R/18/2026] Advertisement for the position of Professor of Practice|Professor of Practice"
    assert feeds.kgp_faculty("<html></html>", src.url, src).status == "unrecognized"

def test_link_pasted_inside_href_keeps_each_advert():
    from radar.parsers import watch
    row = '<tr><td>{0} (On Contract)</td><td><a href="<a href="https://files.x.ac.in/{1}.pdf">https://files.x.ac.in/{1}.pdf</a>" target="_blank"><i></i></a></td></tr>'
    html = "<table>" + row.format("HPC Administrator", "hpc") + row.format("Junior Engineer", "je") + "</table>"
    src = Source(id="k", name="k", kind="watch", url="https://x.ac.in/page")
    items = watch.parse(html, src.url, src).items
    assert [i.url for i in items] == ["https://files.x.ac.in/hpc.pdf", "https://files.x.ac.in/je.pdf"]
    assert "HPC Administrator" in items[0].title
