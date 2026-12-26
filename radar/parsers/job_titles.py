"""Company careers pages that list each opening as a heading, not as a link.

Small IT companies (VRIZE Raipur, Hackshade, Amicus Global...) show "Software Engineer
Java Developer" as an <h3> with an "Apply" mailto or a generic form below it, so there is
nothing for the link watcher to key on. Each heading that names a role becomes an item,
keyed by its text; the paragraph under it (experience, skills) is the description.
A source's `selector` picks the heading elements when the default (h2-h5) is too broad.
A card that opens its own page from a data-link attribute (AIIMS Digital Psychiatry) links
the item there, and a "Deadline: <date>" in its text becomes the last date.
"""

import re

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean, join_url, parse_date

DEFAULT = "h2, h3, h4, h5"
_DEADLINE = re.compile(r"(?i)(?:deadline|last date)[^:]{0,20}:\s*([^|·]{6,40})")
ROLE = re.compile(r"(?i)\b(developer|engineer|analyst|intern(ship)?|trainee|programmer|tester|qa|designer|"
                  r"executive|associate|scientist|architect|administrator|consultant|specialist|"
                  r"devops|full[\s-]?stack|front[\s-]?end|back[\s-]?end|support|operator|lead|manager)\b")
NOT_ROLE = re.compile(r"(?i)^(why|how|what|our|about|life at|benefits|perks|culture|contact|apply|join|"
                      r"current openings|open positions|careers?|faq)\b|\?$")


def _details(head) -> str:
    """Text after the heading, up to the next heading of the same or higher level."""
    parts = []
    for sib in head.find_all_next():
        if sib.name in ("h1", "h2", "h3", "h4", "h5") and sib is not head:
            break
        if sib.name in ("p", "li", "span", "div") and not sib.find(["p", "li", "div"]):
            t = clean(sib.get_text(" "))
            if t and t not in parts:
                parts.append(t)
        if sum(len(p) for p in parts) > 500:
            break
    return " · ".join(parts)[:500]


def parse(html: str, page_url: str, source) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    seen, items = set(), []
    for head in soup.select(getattr(source, "selector", None) or DEFAULT):
        title = clean(head.get_text(" "))
        if not (3 < len(title) < 120) or NOT_ROLE.search(title) or not ROLE.search(title):
            continue
        norm = title.lower()
        if norm in seen:
            continue
        seen.add(norm)
        card = head.find_parent(attrs={"data-link": True})
        details = _details(head)
        due = _DEADLINE.search(details)
        items.append(Item(source_id=source.id, title=title,
                          url=join_url(page_url, card["data-link"]) if card is not None else page_url,
                          notice_url=page_url, description=details,
                          end_date=parse_date(due.group(1)) if due else None,
                          key_hint=f"role:{source.id}:{norm}"))
    return ParseResult("ok" if items else "empty", items)
