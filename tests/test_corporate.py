"""Company careers pages (Corporate tab): role headings, Breezy boards, fresher-only alerts."""

import json

from radar.models import Source
from radar.parsers import breezy, job_titles

PAGE = """<html><body><h2>Why join us?</h2><p>Great culture</p>
<h3>Software Engineer Java Developer</h3><p>Experience 0 to 6 months</p><p>Java, Spring Boot</p>
<h3>Senior Data Engineer</h3><p>5+ years</p>
<h3>Benefits</h3><p>Health insurance</p>
<h3>Software Engineer Java Developer</h3><p>repeated block</p></body></html>"""


def test_role_headings_become_openings():
    src = Source(id="corp-x", name="X", kind="job_titles", url="https://x.in/careers")
    res = job_titles.parse(PAGE, src.url, src)
    assert [i.title for i in res.items] == ["Software Engineer Java Developer", "Senior Data Engineer"]
    first = res.items[0]
    assert "0 to 6 months" in first.description and first.key_hint == "role:corp-x:software engineer java developer"


def test_breezy_board_keeps_only_the_wanted_location():
    feed = [{"id": "a1", "name": "GKE Engineer", "url": "https://n.breezy.hr/p/a1",
             "location": {"city": "Raipur", "country": {"name": "India"}}, "type": {"name": "Full-Time"},
             "published_date": "2026-12-01T00:00:00Z"},
            {"id": "b2", "name": "Sales Executive", "location": {"city": "Phoenix", "country": {"name": "United States"}}}]
    src = Source(id="corp-n", name="N", kind="breezy", url="https://n.breezy.hr/json", location_filter="raipur")
    res = breezy.parse(json.dumps(feed), src.url, src)
    assert [i.title for i in res.items] == ["GKE Engineer"]
    assert res.items[0].key_hint == "breezy:a1" and "Raipur" in res.items[0].description
    assert res.items[0].start_date == "2026-12-01"


def test_fresher_rule_in_sources_picks_junior_tech_roles():
    import re
    import yaml
    corp = [s for s in yaml.safe_load(open("sources/watch_pages.yaml", encoding="utf-8")) if s.get("group") == "corporate"]
    assert corp and all(s.get("alert_only") for s in corp)
    rule = re.compile(corp[0]["alert_on"], re.I)
    for title in ("Software Engineer Java Developer 0 to 6 months", "PHP Developer 1-3 years experience",
                  "Backend Developer Intern", "Angular Developer - Fresher", "IT Support Executive"):
        assert rule.search(title), title
    for title in ("Senior Data Engineer", "Staff Software Engineer", "Technical Lead - Java",
                  "Digital Marketing Intern", "Graphic Designer", "Data Engineer 3+ years", "Distinguished Engineer"):
        assert not rule.search(title), title
