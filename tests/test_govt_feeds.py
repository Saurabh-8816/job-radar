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
