"""Breezy HR job boards (<company>.breezy.hr), read from the board's /json feed.

Every position becomes an item. A source's `location_filter` (regex) keeps only
positions whose location matches, e.g. NucleusTeq's Raipur roles out of its global board.
"""

import json
import re

from ..models import Item, ParseResult
from ..textutil import clean


def _where(p) -> str:
    locs = p.get("locations") or ([p["location"]] if p.get("location") else [])
    names = []
    for loc in locs:
        if not isinstance(loc, dict):
            continue
        sub = lambda k: (loc.get(k) or {}).get("name") if isinstance(loc.get(k), dict) else loc.get(k)
        street = (loc.get("streetAddress") or {}).get("location") if isinstance(loc.get("streetAddress"), dict) else None
        parts = [loc.get("name"), loc.get("city"), sub("state"), sub("country"), street]
        names.append(", ".join(dict.fromkeys(clean(x) for x in parts if x)))
    return "; ".join(n for n in names if n)


def parse(text: str, page_url: str, source) -> ParseResult:
    try:
        positions = json.loads(text)
    except ValueError:
        return ParseResult("unrecognized", [])
    if not isinstance(positions, list):
        return ParseResult("unrecognized", [])
    keep = getattr(source, "location_filter", None)
    keep = re.compile(keep, re.I) if keep else None
    items = []
    for p in positions:
        title, where = clean(p.get("name") or p.get("title")), _where(p)
        if not title or (keep and not keep.search(where)):
            continue
        kind = (p.get("type") or {}).get("name") if isinstance(p.get("type"), dict) else p.get("type")
        items.append(Item(
            source_id=source.id, title=title, url=p.get("url") or page_url, notice_url=page_url,
            description=" · ".join(x for x in (where, clean(kind), clean(p.get("department")), clean(p.get("salary"))) if x),
            start_date=(p.get("published_date") or "")[:10] or None,
            key_hint=f"breezy:{p.get('id') or p.get('friendly_id')}",
        ))
    return ParseResult("ok" if items else "empty", items)
