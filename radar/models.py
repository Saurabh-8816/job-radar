"""Data shapes passed between parsers, the pipeline and the store."""

import hashlib
from dataclasses import dataclass, field

from .textutil import normalize_url


TRACK_PREFIX = "your application: "   # reason marking a notice of a recruitment the user applied to


@dataclass
class Source:
    id: str
    name: str
    kind: str                    # "s3waas" | "watch"
    url: str
    state: str = "CG"
    district: str | None = None
    group: str = ""              # cg-district, cg-state, central, academic, psu, state-board; "phd": PhD admission pages (radar/phd.py)
    category: str = "recruitment"
    filter_jobs: bool = False    # keep only rows/links that look job-related
    selector: str | None = None  # watch pages: CSS scope to ignore menus
    sections: str | None = None  # watch pages: CSS for blocks whose heading names the post
    section_title: str | None = None  # CSS for that heading inside each block, when it isn't an h1-h6 (EIL)
    lead_titles: bool = False    # buttons that don't name the advert take the line above them (HLL Biotech)
    enabled: bool = True
    runner: str = "cloud"        # "local": blocks GitHub's servers, fetched by the laptop relay
    churn_limit: int = 25        # more new links than this in one run = link-format change, absorbed
    region_filter: bool = False  # all-India aggregators: drop other states' posts (profile region_filter)
    render: bool = False         # page is built by JavaScript: open it in a headless browser
    render_wait: str | None = None  # CSS selector the browser waits for (a list filled by a late API call)
    every_hours: int = 0         # 0 = every run; the bulk directory lists are checked less often
    digest: bool = True          # False: partial matches are stored quietly, only clear matches alert
    alert_on: str | None = None  # regex: a title matching it is always an instant alert
    track: str | None = None     # an application the user made here: alert_on matches are pinned as "yours"
    alert_only: bool = False     # only alert_on matches alert (title + description); everything else is stored quietly
    location_filter: str | None = None  # job boards (breezy): keep only positions whose location matches
    use_base: bool = False       # watch pages: resolve links against the page's <base href> (TIFR)
    postback: bool = False       # watch pages: keep javascript:__doPostBack advert links (ASP.NET, PNB)
    onclick_links: bool = False  # watch pages: rows that open their file with onclick="window.location = '…'" (IIT Roorkee)
    key_by_text: bool = False    # watch pages: a link is its URL plus its text (IIT Bhilai renames one link each round)
    phd_only: bool = False       # PhD pages that also list jobs (homepages): keep only PhD notices, so the
                                 # job sources on the same page still see their adverts as new
    skip_on: str | None = None   # PhD pages: other units' notices, by code (IIT Mandi's "SMSS", "IKSMHA")
    row_titles: bool = False     # watch pages: the link names only the advert ("Advt-2026-02"); its table row, listing the posts, is the title (TIFR-CAM)
    table_deadline: bool = True  # watch pages: False when the table's "End Date" isn't the last date to apply (SIDBI)
    url_filter: str | None = None  # sitemaps: keep only URLs matching this regex (CENJOWS /vacancies/)


@dataclass
class Item:
    source_id: str
    title: str
    url: str                                   # main link (first document, or the notice page)
    notice_url: str                            # page the item was found on
    description: str = ""
    docs: list[tuple[str, str]] = field(default_factory=list)  # (label, url)
    start_date: str | None = None
    end_date: str | None = None
    key_hint: str | None = None  # parser-supplied identity when the URL itself isn't stable

    @property
    def key(self) -> str:
        if self.key_hint:
            return self.key_hint
        if self.docs:
            return normalize_url(self.docs[0][1])
        if self.url and self.url != self.notice_url:
            return normalize_url(self.url)
        raw = f"{self.source_id}|{self.title}|{self.start_date}"
        return "h:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


@dataclass
class ParseResult:
    status: str                  # "ok" | "empty" | "unrecognized"
    items: list[Item]
    texts: dict = field(default_factory=dict)  # item key -> (advert text, status) when the source supplies it
