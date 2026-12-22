"""JSON feeds behind institutes' JavaScript-built job pages.

- IIT Delhi IRD project positions (https://ird.iitd.ac.in/current-openings), fed by
  /api/project-positions: every position since 2025, so only those still open are kept.
- IIT Hyderabad careers portal (https://careers.iith.ac.in/jobs), fed by
  /api/v1/jobs/search/?open_only=true&format=json: contract, project and regular staff posts.
- NIT Delhi announcements (the "Recruitment" tab on https://nitdelhi.ac.in/), fed by
  media.nitdelhi.ac.in/api/announcements: faculty, guest-faculty and project adverts.
- IIT Kharagpur faculty openings (erp.iitkgp.ac.in/Jobs/auth/facapps.htm), read from the
  rendered table: its buttons are javascript:void(0), so the plain link reader sees nothing.
"""

import json
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean, today_ist

_DMY = re.compile(r"^(\d{2})-(\d{2})-(\d{4})$")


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


def _ist_day(value) -> str | None:
    """'2026-12-14T18:30:00.000Z' is midnight of 15 Dec in India."""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return _day(value)
    return (moment + timedelta(hours=5, minutes=30)).date().isoformat()


def nitd(text: str, page_url: str, source) -> ParseResult:
    try:
        rows = json.loads(text)["data"]
    except (ValueError, KeyError, TypeError):
        return ParseResult("unrecognized", [])
    home = "https://nitdelhi.ac.in/"
    items = []
    for r in rows:
        title = clean(r.get("announcementTitle"))
        if r.get("announcementType") != "Recruitment" or r.get("isArchived") or not title:
            continue
        docs = []
        for d in r.get("relatedDocuments") or []:
            link = d.get("externalLink") or (urljoin(page_url, quote(d["documentURL"], safe="/@")) if d.get("documentURL") else None)
            if link:
                docs.append((clean(d.get("documentTitle")) or "Document", link))
        items.append(Item(
            source_id=source.id, title=title, url=docs[0][1] if docs else home, notice_url=home,
            description="NIT Delhi recruitment", docs=docs,
            start_date=_ist_day(r.get("websiteReleaseDate") or r.get("announcementDate")),
            key_hint=f"nitd:{r.get('_id')}",
        ))
    return ParseResult("ok" if items else "empty", items)


def _dmy(value) -> str | None:
    m = _DMY.match(clean(value))
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def kgp_faculty(html: str, page_url: str, source) -> ParseResult:
    rows = BeautifulSoup(html or "", "lxml").select("#advt_tab tbody tr")
    today, items = today_ist().isoformat(), []
    for tr in rows:
        cells = [clean(td.get_text(" ")) for td in tr.find_all("td")]
        if len(cells) < 5 or not cells[1]:
            continue
        advert, position, opens, closes = cells[1], cells[2], _dmy(cells[3]), _dmy(cells[4])
        if closes and closes < today:
            continue
        items.append(Item(
            source_id=source.id, title=f"{advert} – {position}" if position else advert,
            url=page_url, notice_url=page_url, description="IIT Kharagpur faculty recruitment",
            start_date=opens, end_date=closes, key_hint=f"kgp-fac:{advert}|{position}",
        ))
    return ParseResult("ok" if items else ("empty" if rows else "unrecognized"), items)
