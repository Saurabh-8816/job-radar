"""JSON feeds behind two institutes' JavaScript-built job pages.

- IIT Delhi IRD project positions (https://ird.iitd.ac.in/current-openings), fed by
  /api/project-positions: every position since 2025, so only those still open are kept.
- IIT Hyderabad careers portal (https://careers.iith.ac.in/jobs), fed by
  /api/v1/jobs/search/?open_only=true&format=json: contract, project and regular staff posts.
"""

import json
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean, today_ist


def _plain(html) -> str:
    soup = BeautifulSoup(str(html or ""), "lxml")
    for tag in soup(["style", "script"]):   # posts pasted from Word carry their stylesheet
        tag.decompose()
    return clean(soup.get_text(" "))


def _day(value) -> str | None:
    return str(value)[:10] if value else None


def iitd(text: str, page_url: str, source) -> ParseResult:
    try:
        rows = json.loads(text)
    except ValueError:
        return ParseResult("unrecognized", [])
    if not isinstance(rows, list):
        return ParseResult("unrecognized", [])
    page, today = urljoin(page_url, "/current-openings"), today_ist().isoformat()
    items = []
    for r in rows:
        last = _day(r.get("LastDate"))
        if not r.get("ProjectTitle") or (last and last < today):
            continue
        pdf = urljoin(page_url, "/api/" + quote(r["FilePath"])) if r.get("FilePath") else None
        advt, dept = clean(r.get("AdvtNo")), clean(r.get("DeptCentre"))
        items.append(Item(
            source_id=source.id, url=pdf or page, notice_url=page,
            title=f"Project position, {dept}: {clean(r['ProjectTitle'])}" + (f" ({advt})" if advt else ""),
            description=" · ".join(x for x in (
                "IIT Delhi project staff recruitment", f"PI: {clean(r.get('PIName'))}" if r.get("PIName") else "",
                "walk-in" if str(r.get("WalkIn")).lower() == "yes" else "") if x),
            docs=[("Advertisement", pdf)] if pdf else [],
            start_date=_day(r.get("created_at")), end_date=last, key_hint=f"iitd-ird:{r.get('id')}",
        ))
    return ParseResult("ok" if items else "empty", items)


def iith(text: str, page_url: str, source) -> ParseResult:
    try:
        rows = json.loads(text)["results"]
    except (ValueError, KeyError, TypeError):
        return ParseResult("unrecognized", [])
    items, texts = [], {}
    for r in rows:
        title = clean(r.get("title"))
        if not title:
            continue
        depts = ", ".join(clean(d.get("name")) for d in r.get("departments") or [] if d.get("name"))
        kind = clean(r.get("job_type"))
        age = f"max age {r['maximum_age']}" if r.get("maximum_age") else ""
        item = Item(
            source_id=source.id, title=title + (f" – {depts}" if depts else ""),
            url=urljoin(page_url, f"/jobs/{r.get('id')}"), notice_url=urljoin(page_url, "/jobs"),
            description=" · ".join(x for x in ("IIT Hyderabad recruitment", kind, age) if x),
            start_date=_day(r.get("start_date")), end_date=_day(r.get("end_date")), key_hint=f"iith:{r.get('id')}",
        )
        items.append(item)
        # The full advert comes with the feed. It's judged as advert text, where a passing
        # "knowledge of computers" (electrical JE, accountant) doesn't count as an IT post.
        if body := _plain(r.get("description")):
            texts[item.key] = (body, "read")
    return ParseResult("ok" if items else "empty", items, texts)
