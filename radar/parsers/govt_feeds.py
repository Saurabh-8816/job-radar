"""Two central recruiters whose rebuilt sites (Dec 2026) no longer link their notices.

- UPSC (https://upsc.gov.in/advertisements/): each advert's PDF opens from a button, so the
  row has no link to it. The PDF addresses are in the page's embedded data, matched by file name.
- Navodaya Vidyalaya Samiti (https://navodaya.gov.in/): notices come from
  /api/public/media?media_type_id=7 ("Recruitment"); on the page they all link to "#".
"""

import json
import re

from bs4 import BeautifulSoup

from ..models import Item, ParseResult
from ..textutil import clean, join_url, parse_date

_UPLOAD = re.compile(r"https?://[^\"\\\s<>]+/uploads/[^\"\\\s<>]+\.pdf", re.I)


def upsc(html: str, page_url: str, source) -> ParseResult:
    soup = BeautifulSoup(html, "lxml")
    uploads = {u.rsplit("/", 1)[1]: u for u in _UPLOAD.findall(html)}
    if soup.select_one("table") is None:
        return ParseResult("unrecognized", [])
    items = []
    for row in soup.select("table tbody tr"):
        cells = row.find_all("td")
        names = [b.get("title") for b in row.select("button[title]")]
        title = clean(cells[0].get_text(" ")) if cells else ""
        if not title:
            continue
        docs = [(name, uploads[name]) for name in names if name in uploads]
        items.append(Item(
            source_id=source.id, title=f"UPSC recruitment {title}", url=docs[0][1] if docs else page_url,
            notice_url=page_url, docs=docs, description="Apply at https://upsconline.nic.in",
            start_date=parse_date(cells[1].get_text(" ")) if len(cells) > 1 else None,
            key_hint=f"upsc-advt:{re.sub(r'[^0-9]+', '-', title).strip('-')}",
        ))
    return ParseResult("ok" if items else "empty", items)


def navodaya(text: str, page_url: str, source) -> ParseResult:
    try:
        rows = json.loads(text)["data"]["items"]
    except (ValueError, KeyError, TypeError):
        return ParseResult("unrecognized", [])
    items = []
    for r in rows:
        title = clean(r.get("title_english") or r.get("title_hindi"))
        link = r.get("external_url") or r.get("download_url") or r.get("hindi_download_url")
        if not title:
            continue
        url = join_url(page_url, link) if link else "https://navodaya.gov.in/"
        items.append(Item(
            source_id=source.id, title=title, url=url, notice_url="https://navodaya.gov.in/",
            description=clean(r.get("description_english") or ""),
            # no `docs`: the download address doesn't end in .pdf, so the reader follows `url` instead
            start_date=r.get("start_date"), end_date=r.get("end_date"), key_hint=f"nvs-media:{r.get('id')}",
        ))
    return ParseResult("ok" if items else "empty", items)
