"""Central recruiters whose rebuilt sites (Dec 2026) no longer read as plain lists of links.

- UPSC (https://upsc.gov.in/advertisements/): each advert's PDF opens from a button, so the
  row has no link to it. The PDF addresses are in the page's embedded data, matched by file name.
- Navodaya Vidyalaya Samiti (https://navodaya.gov.in/): notices come from
  /api/public/media?media_type_id=7 ("Recruitment"); on the page they all link to "#".
- WAPCOS (https://www.wapcos.co.in/english/career/): one box per advert. Read link by link,
  every notice was named after a file ("CV FORMAT PDF 152.2 KB") with no date.
- NIRDPR Hyderabad (http://career.nirdpr.in/): the page is a shell; its "Current Openings"
  come from POST Service.aspx/getActivePositions. In a browser the http address gets
  upgraded to https, which the host doesn't serve, so the feed is asked for directly.
"""

import json
import re

from bs4 import BeautifulSoup

from ..fetch import post_json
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


_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DOC_ID = re.compile(r"/doc/([0-9a-f-]{36})/", re.I)
_FORM_FILE = re.compile(r"cv[\s_-]*format|application[\s_-]*form|format|proforma|bio[\s_-]*data", re.I)


def _when(el) -> str | None:
    if el is None:
        return None
    m = _ISO_DATE.match(el.get("datetime") or "")
    return m.group(0) if m else parse_date(el.get_text(" "))


def _file_name(a) -> str:
    label = clean(a.get("aria-label") or "")
    if label.lower().startswith("download "):
        return label[9:]
    info = a.find_parent("li")
    span = info.select_one(".career-document-info span") if info else None
    return clean(span.get_text(" ")) if span else "Document"


def wapcos(html: str, page_url: str, source) -> ParseResult:
    """One notice per advert box: "<post> (Advt. <number>)", the closing date, and the
    advert PDF as its link. The files open from /doc/<id>/?download=1 (a PDF without a
    .pdf name), so the reader follows `url`; the other address, /doc/<id>/, is a viewer
    page. Corrigenda and date extensions are notices of their own."""
    soup = BeautifulSoup(html, "lxml")
    boxes = soup.select("details.career-advert")
    if not boxes:
        listed = soup.select_one(".career-portal, .career-advertisements")
        return ParseResult("empty" if listed else "unrecognized", [])
    items = []
    for box in boxes:
        ref_el, post_el = box.select_one(".career-reference"), box.select_one("summary strong")
        ref = clean(ref_el.get_text(" ")) if ref_el else ""
        post = clean(post_el.get_text(" ")) if post_el else ""
        if not (ref or post):
            continue
        label = ref if ref.lower().startswith("advt") else f"Advt. {ref}"
        name = f"{post} ({label})" if ref and post else (post or label)
        closing = _when(box.select_one(".career-closing time"))
        issued = None
        for dt in box.select(".career-dates dt"):
            dd = dt.find_next_sibling("dd")
            if "issue" in dt.get_text().lower() and dd is not None:
                issued = _when(dd.find("time")) or parse_date(dd.get_text(" "))
        apply = next((a["href"] for a in box.find_all("a", href=True) if "rep.wapcos" in a["href"]), None)
        adverts, corrigenda = [], []
        for a in box.select('a[href*="download=1"]'):
            section = a.find_parent("section")
            pile = corrigenda if section is not None and re.match(
                r"career-(corrigend|correction)", section.get("id") or "") else adverts
            pile.append((_file_name(a), join_url(page_url, a["href"])))
        advert = next((d for d in adverts if not _FORM_FILE.search(d[0])), adverts[0] if adverts else None)
        items.append(Item(
            source_id=source.id, title=name[:300], url=advert[1] if advert else (apply or page_url),
            notice_url=page_url, description=f"Apply online: {apply}" if apply else "",
            start_date=issued, end_date=closing,
            # the box's record id: advert numbers get reused (WAP/HR/Empt./Advt./2026-02, Sep and Dec 2026)
            key_hint="wapcos-advt:" + (box.get("id", "").removeprefix("career-advert-")
                                       or re.sub(r"[^0-9a-z]+", "-", ref.lower()).strip("-")),
        ))
        for file, url in corrigenda:
            doc = _DOC_ID.search(url)
            items.append(Item(
                source_id=source.id, title=f"Corrigendum – {name} – {file}"[:300], url=url,
                notice_url=page_url, start_date=None, end_date=closing,
                key_hint=f"wapcos-doc:{doc.group(1) if doc else url}",
            ))
    return ParseResult("ok" if items else "empty", items)


def nirdpr(html: str, page_url: str, source, post=post_json) -> ParseResult:
    """One notice per advert in the portal's open-positions feed ({"d": {"A": open posts,
    "B": closed adverts}}), named after every post in it; the advert PDF is its link and the
    posts' qualification, minimum experience and age limits go in the description."""
    if "getActivePositions" not in html:
        return ParseResult("unrecognized", [])
    r = post(join_url(page_url, "Service.aspx/getActivePositions"), {})
    if not r.ok:
        raise RuntimeError(f"openings feed: {r.error}")
    try:
        posts = (json.loads(r.text).get("d") or {}).get("A") or []
    except (ValueError, AttributeError):
        return ParseResult("unrecognized", [])
    adverts: dict[str, list] = {}
    for p in posts:
        if p.get("advNo"):
            adverts.setdefault(str(p["advNo"]), []).append(p)
    items = []
    for number, group in adverts.items():
        first = group[0]
        names = list(dict.fromkeys(clean(p.get("NAME_OF_THE_POST") or "") for p in group))
        lines = []
        for p in group:
            years = p.get("minEssExp")
            need = "none (freshers can apply)" if years in (0, "0") else (f"at least {years} years" if years else "see advert")
            lines.append(f"{clean(p.get('NAME_OF_THE_POST') or '')}: {p.get('Qualification') or 'see advert'}; "
                         f"experience {need}; age {p.get('Age') or 'see advert'}")
        if first.get("Center"):
            lines.insert(0, f"Centre: {first['Center']}")
        lines.append(f"Apply online: {page_url}")
        items.append(Item(
            source_id=source.id, title=f"NIRDPR Hyderabad Advt. {number}: {', '.join(names)}"[:300],
            url=join_url(page_url, first["Download"]) if first.get("Download") else page_url,
            notice_url=page_url, description="\n".join(lines),
            start_date=parse_date(first.get("DoC") or ""), end_date=parse_date(first.get("CLOSING_DATE") or ""),
            key_hint="nirdpr-advt:" + re.sub(r"[^0-9a-z]+", "-", number.lower()).strip("-"),
        ))
    return ParseResult("ok" if items else "empty", items)
