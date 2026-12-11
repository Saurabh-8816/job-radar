"""LinkedIn's public (signed-out) job search, read from its guest listing endpoint:

  https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=..&location=..

It answers with job cards (title, company, place, date, link). It returns ~10 cards per query
and won't page further, so a source is one narrow keyword search ("python", "data analyst"...)
for a region. This catches the many Raipur/Bhilai companies that post only on LinkedIn.

A source's `location_filter` (regex) keeps only cards whose place matches.
"""

import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean

_JOB_ID = re.compile(r"-(\d{8,})(?:\?|$)|currentJobId=(\d{8,})|/jobs/view/(\d{8,})")


def _job_id(url: str) -> str | None:
    m = _JOB_ID.search(url or "")
    return next((g for g in m.groups() if g), None) if m else None


def parse(html: str, page_url: str, source) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.base-card, li div.base-search-card")
    if not cards and "jobs-guest" not in page_url and "linkedin" not in urlsplit(page_url).netloc:
        return ParseResult("unrecognized", [])
    keep = getattr(source, "location_filter", None)
    keep = re.compile(keep, re.I) if keep else None
    items, seen = [], set()
    for card in cards:
        link = card.select_one("a.base-card__full-link, a[href*='/jobs/view/']")
        title = clean((card.select_one("h3") or link or card).get_text(" "))
        company = clean((card.select_one("h4") or card.new_tag("x")).get_text(" "))
        place = clean((card.select_one(".job-search-card__location") or card.new_tag("x")).get_text(" "))
        when = card.select_one("time")
        url = (link["href"].split("?")[0] if link and link.get("href") else "")
        job = _job_id(url) or card.get("data-entity-urn", "").rsplit(":", 1)[-1] or None
        if not title or not url or (keep and not keep.search(place)) or (job and job in seen):
            continue
        seen.add(job)
        items.append(Item(
            source_id=source.id, title=f"{title} – {company}" if company else title,
            url=url, notice_url=url, description=" · ".join(x for x in (company, place) if x),
            start_date=(when.get("datetime") if when else None),
            key_hint=f"linkedin:{job}" if job else None,
        ))
    return ParseResult("ok" if items else "empty", items)
