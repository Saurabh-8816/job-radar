"""UPSC adverts (PDF behind a button) and the Navodaya recruitment feed."""

import json

from radar.models import Source
from radar.parsers import govt_feeds as feeds


def test_upsc_advert_gets_its_pdf():
    html = ('<table><tbody><tr><td>Advertisement No. - 15 - 2026</td><td>11/12/2026</td><td>773 KB</td>'
            '<td><a href="https://upsconline.nic.in/">Apply Now</a></td>'
            '<td><button title="AdvtNo-15-2026-Engl-111226.pdf">View</button></td></tr></tbody></table>'
            r'<script>self.__next_f.push([1,"{\"url\":\"https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf\"}"])</script>')
    src = Source(id="upsc", name="u", kind="upsc_adverts", url="https://upsc.gov.in/advertisements/")
    item, = feeds.upsc(html, src.url, src).items
    assert item.url == "https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf"
    assert item.key == "upsc-advt:15-2026" and item.start_date == "2026-12-11"
    assert feeds.upsc("<p>Loading</p>", src.url, src).status == "unrecognized"


def test_navodaya_feed():
    row = {"id": 348, "source_type": "FILE", "external_url": None, "title_english": "Junior Secretariat Assistant",
           "start_date": "2026-12-12", "end_date": None, "download_url": "/api/public/media/348/download?organization_id=100"}
    src = Source(id="n", name="n", kind="navodaya", url="https://navodaya.gov.in/api/public/media?media_type_id=7")
    item, = feeds.navodaya(json.dumps({"data": {"items": [row]}}), src.url, src).items
    assert item.url == "https://navodaya.gov.in/api/public/media/348/download?organization_id=100"
    assert item.key == "nvs-media:348"


def _wapcos_box(uid, ref, post, closes, issued, files="", corrigenda=""):
    return (f'<details class="accordion-item career-advert" id="career-advert-{uid}"><summary>'
            f'<span class="career-reference">{ref}</span><strong>{post}</strong>'
            f'<span class="career-closing"><span>Closing date <time datetime="{closes}">x</time></span></span></summary>'
            f'<div class="career-advert-body"><dl class="career-dates"><div><dt>Issue date</dt>'
            f'<dd><time datetime="{issued}">x</time></dd></div></dl>'
            f'<a class="btn career-apply-link" href="https://rep.wapcos.co.in/careers/{ref}/">Apply on REP</a>'
            f'<section id="career-documents-{uid}"><h2>Advertisement documents</h2><ul>{files}</ul></section>'
            f'<section id="career-corrigenda-{uid}"><ul>{corrigenda}</ul></section></div></details>')


def _wapcos_file(doc, name):
    return (f'<li><span>{name}</span><a aria-label="View {name}" href="/english/doc/{doc}/?return_to=/english/career/">View</a>'
            f'<a aria-label="Download {name}" href="/english/doc/{doc}/?download=1">Download</a></li>')


def test_wapcos_one_notice_per_advert_named_after_the_post():
    """The Hindi page, read link by link, named every notice after a file ("CV FORMAT PDF
    152.2 KB देखें डाउनलोड करें") with no date. Each box is one advert."""
    cv, advt, corr = ("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222",
                      "33333333-3333-3333-3333-333333333333")
    html = ('<div class="career-portal"><div class="career-advertisements">'
            + _wapcos_box("aaaa", "WAPCOS/HR/CONS/TECH/2026", "Engagement of Technical Manpower", "2027-01-04", "2026-12-14",
                          _wapcos_file(cv, "CV_Format.pdf") + _wapcos_file(advt, "Advertisement.pdf"),
                          _wapcos_file(corr, "Date_Extension.pdf"))
            + _wapcos_box("bbbb", "Advt.No. - 39/2026", "Director (Finance)", "2026-04-09", "2026-03-30")
            + '</div></div>')
    src = Source(id="w", name="WAPCOS", kind="wapcos_careers", url="https://www.wapcos.co.in/english/career/")
    advert, corrigendum, director = feeds.wapcos(html, src.url, src).items
    assert advert.title == "Engagement of Technical Manpower (Advt. WAPCOS/HR/CONS/TECH/2026)"
    assert (advert.start_date, advert.end_date) == ("2026-12-14", "2027-01-04")
    assert advert.url == f"https://www.wapcos.co.in/english/doc/{advt}/?download=1"   # the advert, not the CV form
    assert advert.key == "wapcos-advt:aaaa" and "rep.wapcos.co.in" in advert.description
    assert corrigendum.title.startswith("Corrigendum – Engagement of Technical Manpower")
    assert corrigendum.key == f"wapcos-doc:{corr}" and corrigendum.end_date == "2027-01-04"
    assert director.title == "Director (Finance) (Advt.No. - 39/2026)"
    assert director.url == "https://rep.wapcos.co.in/careers/Advt.No. - 39/2026/"   # no files: the apply page
    assert feeds.wapcos('<div class="career-portal">No advertisements</div>', src.url, src).status == "empty"
    assert feeds.wapcos("<p>Maintenance</p>", src.url, src).status == "unrecognized"


def test_nirdpr_one_notice_per_advert_from_the_feed():
    from radar.fetch import Response
    posts = [{"advNo": "31/2026", "Center": "CGARD", "NAME_OF_THE_POST": "Project Scientist B – Web Applications",
              "Qualification": "Graduation/Post Graduation", "Age": "0-35 Yrs", "minEssExp": 0, "DoC": "17/12/2026",
              "CLOSING_DATE": "01/01/2027", "Download": "Uploads/RAdvertisment/RAdv_31_2026.pdf"},
             {"advNo": "31/2026", "Center": "CGARD", "NAME_OF_THE_POST": "Project Scientist C – Web Applications",
              "Qualification": "Graduation/Post Graduation", "Age": "0-40 Yrs", "minEssExp": 3, "DoC": "17/12/2026",
              "CLOSING_DATE": "01/01/2027", "Download": "Uploads/RAdvertisment/RAdv_31_2026.pdf"}]
    asked = []

    def post(url, payload):
        asked.append(url)
        return Response(url, True, 200, text=json.dumps({"d": {"A": posts, "B": []}}))

    src = Source(id="nirdpr-careers", name="n", kind="nirdpr_ors", url="http://career.nirdpr.in/")
    shell = '<script>$.ajax({url: "Service.aspx/getActivePositions"})</script>'
    item, = feeds.nirdpr(shell, src.url, src, post=post).items
    assert asked == ["http://career.nirdpr.in/Service.aspx/getActivePositions"]
    assert item.title.startswith("NIRDPR Hyderabad Advt. 31/2026: Project Scientist B – Web Applications, Project Scientist C")
    assert item.url == "http://career.nirdpr.in/Uploads/RAdvertisment/RAdv_31_2026.pdf"
    assert item.end_date == "2027-01-01" and item.key == "nirdpr-advt:31-2026"
    assert "freshers can apply" in item.description and "at least 3 years" in item.description
    empty = lambda url, payload: Response(url, True, 200, text='{"d": {"A": [], "B": []}}')
    assert feeds.nirdpr(shell, src.url, src, post=empty).status == "empty"
    assert feeds.nirdpr("<p>maintenance</p>", src.url, src, post=post).status == "unrecognized"
