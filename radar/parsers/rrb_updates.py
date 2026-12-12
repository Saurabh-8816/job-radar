"""Railway Recruitment Boards: the "Updates about recruitments" list on a board's page of the
common RRB portal (https://rrb.indianrailways.gov.in/<board>).

Each entry reads "(06/2026)  Notification (12-12-2026)" and links to
/getdata?loc=<board>&cenum=06/2026&category=Notification. RRB reuses that link for every later
update of the same CEN and category, so an update is identified by CEN + category + date
(a URL key would miss the second "Notification" of a CEN). CENs are common to all boards, so
one board's list carries every new recruitment.
"""

import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean

_CEN = re.compile(r"\(?\s*((?:RPF\s+|RRC\s+)?\d{2}/\d{4})\s*\)?")
_DATE = re.compile(r"\((\d{2})-(\d{2})-(\d{4})\)")


def parse(html: str, page_url: str, source) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    box = soup.select_one("#nav-tabContent") or soup.select_one("#notificationsCollectData")
    if box is None:
        return ParseResult("unrecognized", [])
    board = (urlsplit(page_url).path.strip("/").split("/") or [""])[0].title() or "RRB"
    items, seen = [], set()
    for a in box.select("li a[href]"):
        url = urljoin(page_url, a["href"])
        q = parse_qs(urlsplit(url).query)
        strong = a.find("strong")
        cen = clean(strong.get_text(" ")) if strong else ""
        m = _CEN.search(cen) or _CEN.search(q.get("cenum", [""])[0])
        cen = m.group(1) if m else (q.get("cenum", [""])[0] or "?")
        date = _DATE.search(a.get_text(" "))
        iso = f"{date.group(3)}-{date.group(2)}-{date.group(1)}" if date else None
        category = (q.get("category", [""])[0] or clean(_DATE.sub("", a.get_text(" ")).replace(cen, "").strip(" ()"))).strip()
        key = f"rrb:{cen}:{category.lower()}:{iso}"
        if key in seen:
            continue
        seen.add(key)
        items.append(Item(
            source_id=source.id,
            title=f"RRB CEN {cen} – {category}" + (f" ({date.group(1)}-{date.group(2)}-{date.group(3)})" if date else ""),
            url=url, notice_url=page_url,
            description=f"Railway Recruitment Boards · CEN {cen} · {category} · listed on RRB {board}",
            start_date=iso, key_hint=key,
        ))
    return ParseResult("ok" if items else "empty", items)
