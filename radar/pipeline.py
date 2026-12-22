"""One radar run: fetch → parse → store → read adverts → classify → alert → dashboard.

Pages from sites that block GitHub arrive as inbox files from the laptop relay and
go through the same `_ingest` path as pages fetched here.
"""

import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from rapidfuzz import fuzz, process

from .models import TRACK_PREFIX
from . import DEFAULT_DB, commands, dashboard, phd, relay, render
from .classify import Classifier
from .docs import read_item_docs
from .fetch import fetch_many
from .notify import Telegram, format_alert, format_line
from .parsers import parse
from .parsers.watch import is_document
from .pdftext import ocr_languages
from .sources import due, load_sources
from .store import Store
from .textutil import now_ist, now_ist_iso, today_ist

MAX_INDIVIDUAL_ALERTS = 10



@dataclass
class RunOptions:
    only: str | None = None
    dry_run: bool = False
    read_docs: bool = True
    ocr: bool = True
    all_new: bool = False          # backtest: treat every item as new (use with a scratch DB)
    doc_item_limit: int = 40       # adverts read per run; the rest wait for the next run
    doc_time_budget: int = 600     # seconds of advert reading (mostly OCR) per run; leftovers wait
    workers: int = 32               # different sites, so many at once is polite enough
    build_site: bool = True
    db_path: Path = DEFAULT_DB
    runner: str = "all"            # "cloud" on GitHub: skip sources only the laptop can reach
    ingest_inbox: bool = True


@dataclass
class _Run:
    store: Store
    clf: Classifier
    opts: RunOptions
    stats: Counter = field(default_factory=Counter)
    new_ids: list = field(default_factory=list)
    baselined_now: list = field(default_factory=list)
    full_text: dict = field(default_factory=dict)   # row id -> relay advert text before DB truncation
    quiet: set = field(default_factory=set)         # sources whose partial matches skip the digest
    alert_on: dict = field(default_factory=dict)    # source id -> title pattern that always alerts


def run(opts: RunOptions) -> Counter:
    ctx = _Run(Store(opts.db_path), Classifier.load(), opts)
    store, clf, stats = ctx.store, ctx.clf, ctx.stats
    tg = Telegram(opts.dry_run)
    today = today_ist()

    commands.process(tg, store)
    _backfill_deadlines(store, clf, today)
    sources = load_sources(opts.only, runner=None if opts.runner == "all" else opts.runner)
    ctx.quiet = {s.id for s in sources if not s.digest}
    ctx.alert_on = {s.id: AlertRule.of(s) for s in sources if AlertRule.applies(s)}
    sources = due(sources, store.last_runs(), now_ist())
    for s in sources:
        store.sync_source(s)
    store.commit()

    # Sites that have refused GitHub for 3+ runs get one quick attempt (the laptop relay
    # is covering them); normal sites get the full timeout. Keeps dead sites cheap.
    # The bulk directory lists get one short try too: there are thousands, many NIC-hosted
    # ones refuse GitHub, and a site missed now is simply due again next run.
    streaks = store.cloud_streaks()
    blocked = {s.url for s in sources if streaks.get(s.id, 0) >= 3}
    bulk = {s.url for s in sources if s.every_hours} - blocked
    rendered = [s for s in sources if s.render]
    plain = [s for s in sources if not s.render]
    print(f"Fetching {len(sources)} sources ({len(bulk)} from the bulk lists, {len(blocked)} quick retries "
          f"of sites blocking GitHub, {len(rendered)} JavaScript sites in a browser)…")
    started = time.monotonic()
    responses = fetch_many([s.url for s in plain if s.url not in blocked and s.url not in bulk],
                           workers=opts.workers, timeout=25)
    responses.update(fetch_many([s.url for s in plain if s.url in bulk],
                                workers=opts.workers, timeout=12, retries=0, total_timeout=20))
    responses.update(fetch_many([s.url for s in plain if s.url in blocked],
                                workers=opts.workers, timeout=8, retries=0, total_timeout=12))
    waits = {s.url: s.render_wait for s in rendered if s.render_wait}
    responses.update(render.render_many([s.url for s in rendered if s.url not in blocked], wait_for=waits))
    responses.update(render.render_many([s.url for s in rendered if s.url in blocked], timeout=12, wait_for=waits))
    print(f"  fetched in {time.monotonic() - started:.0f}s")
    for s in sources:
        r = responses[s.url]
        store.cloud_result(s.id, r.ok)
        if not r.ok:
            store.source_failed(s.id, r.error or "fetch failed")
            stats["sources_failed"] += 1
            continue
        try:
            result = parse(s, r.text, s.url)
        except Exception as e:   # one odd page must not stop every other source's alerts
            print(f"  parser crashed on {s.id}: {e!r}")
            store.source_failed(s.id, f"parser error: {e!r}"[:200], status="unrecognized")
            stats["sources_unrecognized"] += 1
            continue
        _ingest(ctx, s, result.status, result.items, result.texts)

    if opts.ingest_inbox:
        _ingest_inbox(ctx)
    store.commit()

    for row_id in ctx.new_ids:  # first pass: listing text, plus advert text the relay sent
        row = store.get(row_id)
        body = ctx.full_text.get(row_id) or row["doc_text"] or ""
        _classify(store, clf, row, today, body, row["doc_status"] if body else None,
                  quiet=ctx.quiet, alert_on=ctx.alert_on)
    store.commit()

    if opts.read_docs:
        stats.update(read_documents(store, clf, opts, today, ctx.quiet, ctx.alert_on))
    stats["duplicates"] = _dedupe(store, ctx.new_ids)
    store.commit()

    stats["alerts"] = send_alerts(store, tg, today)
    if ctx.baselined_now:
        _baseline_note(tg, ctx.baselined_now, stats)
    if opts.build_site:
        dashboard.build(store)
    store.close()
    return stats


def _ingest(ctx: _Run, s, status: str, items, doc_texts: dict | None = None):
    store, stats = ctx.store, ctx.stats
    if status == "unrecognized":
        store.source_failed(s.id, "page layout not recognised", status="unrecognized")
        stats["sources_unrecognized"] += 1
        return
    if s.filter_jobs:
        items = [i for i in items if ctx.clf.is_job_related(f"{i.title} {i.description} {i.url}")]
    if s.phd_only:
        items = [i for i in items if phd.is_phd_notice(i.title, i.description, i.url)]
    if s.region_filter:
        items = [i for i in items if ctx.clf.in_region(i.title)]
    baseline = not ctx.opts.all_new and not store.is_baselined(s.id)
    churn = None
    if not baseline and s.kind == "watch":
        unseen = len(store.unknown_keys(i.key for i in items))
        if unseen > s.churn_limit:
            # A careers page never posts dozens of notices between two runs (aggregators
            # get a higher per-source limit); this is the site changing its link format.
            # Absorb silently and flag it for review.
            baseline, churn = True, f"{unseen} links changed at once; absorbed without alerts"
    # Nov 2026: links to a portal's bare root (rects.immt.res.in) were keyed by URL alone,
    # so several notices sharing one were stored as one. Now each is keyed by its text; on
    # a source's first run since, the older siblings that surface are recorded silently.
    portal_marker = f"portal_keys:{s.id}"
    url_only = store.url_only_keys(s.id) if not baseline and not store.get_meta(portal_marker) else set()
    for item in items:
        quiet = baseline or store.surfaced_sibling(item, url_only)
        text, doc_status = (doc_texts or {}).get(item.key, ("", None))
        if doc_status is None:
            doc_status = "skipped" if (quiet and s.kind == "watch") else "pending"
        row_id = store.insert_item(item, quiet, doc_status, doc_text=text)
        if row_id:
            ctx.new_ids.append(row_id)
            if text:
                ctx.full_text[row_id] = text
            stats["items_baseline" if quiet else "items_new"] += 1
    if not store.get_meta(portal_marker):
        store.set_meta(portal_marker, "1")
    store.source_ok(s.id, status, len(items), baselined=True)
    if churn:
        store.flag_source(s.id, churn)
        stats["sources_churned"] += 1
    stats["sources_ok"] += 1
    if baseline and not churn:
        ctx.baselined_now.append(s)


def _ingest_inbox(ctx: _Run):
    done = []
    for path, generated, entries in relay.load_inbox():
        for source, status, error, items, doc_texts in entries:
            ctx.store.sync_source(source)
            ctx.store.laptop_checked(source.id, generated or now_ist_iso())
            if not source.digest:
                ctx.quiet.add(source.id)
            if AlertRule.applies(source):
                ctx.alert_on[source.id] = AlertRule.of(source)
            if status == "failed":
                ctx.store.source_failed(source.id, f"from laptop: {error or 'fetch failed'}")
                ctx.stats["sources_failed"] += 1
            else:
                _ingest(ctx, source, status, items, doc_texts)
        if generated and generated > (ctx.store.get_meta("relay_last") or ""):
            ctx.store.set_meta("relay_last", generated)
        ctx.stats["inbox_files"] += 1
        done.append(path)
    ctx.store.commit()
    if not ctx.opts.dry_run:
        for path in done:
            path.unlink()


DEADLINE_RULES = "words-v2"   # bump when profile deadline_before/after learn new phrases


def _backfill_deadlines(store, clf, today):
    """Re-read undated notices' deadlines from the advert text already stored, once per
    version of the deadline rules: v1 dates in words ("15th November, 2026"); v2 "last
    day for applying …" (EXIM Bank), "applications close on", "apply by"."""
    if store.get_meta("deadline_backfill") == DEADLINE_RULES:
        return
    since = (today - timedelta(days=60)).isoformat()
    rows = store.db.execute(
        """SELECT id, title, description, doc_text, end_date FROM items
           WHERE deadline IS NULL AND kind='new' AND tier IN ('A','B') AND first_seen >= ?""", (since,)).fetchall()
    found = 0
    for r in rows:
        d = clf._deadline(r["doc_text"] or "", r["end_date"], today, f"{r['title']} {r['description'] or ''}")
        if d:
            store.db.execute("UPDATE items SET deadline=? WHERE id=?", (d, r["id"]))
            found += 1
    store.set_meta("deadline_backfill", DEADLINE_RULES)
    store.commit()
    print(f"Deadline backfill: {found} of {len(rows)} undated notices got a last date")


_MIN_YEARS = re.compile(r"(?<![–\-\d])\b([3-9]|1\d)\s*(\+|-|–|to)?\s*\d*\s*(years?|yrs)\b", re.I)


@dataclass
class AlertRule:
    """A source's alert_on pattern; `track` names the application it follows, if any.
    PhD admission pages (group "phd") use radar/phd.py instead of a pattern."""
    pattern: re.Pattern | None
    track: str | None = None
    exclusive: bool = False     # alert_only: what doesn't match is stored quietly (tier C)
    phd: bool = False
    skip: re.Pattern | None = None   # PhD pages: another unit's notice (IIT Mandi's school codes)

    @staticmethod
    def applies(source) -> bool:
        return bool(source.alert_on) or source.group == "phd"

    @classmethod
    def of(cls, source) -> "AlertRule":
        skip = getattr(source, "skip_on", None)
        return cls(re.compile(source.alert_on, re.I) if source.alert_on else None, source.track,
                   bool(getattr(source, "alert_only", False)), source.group == "phd",
                   re.compile(skip) if skip else None)

    def search(self, text: str):
        return self.pattern.search(text) if self.pattern else None

    def matches(self, row) -> bool:
        """The title against the pattern; a PhD notice by its title, row text and file name."""
        if self.phd:
            title, desc, url = row["title"] or "", row["description"] or "", row["url"] or ""
            if self.skip and self.skip.search(f"{title} {phd.file_words(url)} {desc[:100]}"):
                return False
            return phd.is_phd_notice(title, desc, url)
        return bool(self.search(row["title"] or ""))


# A menu link to a site's careers section ("Careers", "Career at IRDAI", "Project Staff") is not an
# advert: the page behind it lists every department (IRDAI: "…Information Technology…") and matches.
_NAV_LINK = re.compile(r"(?i)^\s*(careers?|careers?\s+(at|with)\s+[\w .&-]{2,40}|jobs?|job\s+openings?|current\s+openings?"
                       r"|openings?|vacanc(y|ies)|recruitments?|opportunit(y|ies)|work\s+with\s+us|join\s+us"
                       r"|project\s+staff|contractual\s+staff|(recruitment|career|job)s?\s+(notifications?|notices?)"
                       r"|results?(\s*(&|and)\s*merit\s+lists?)?|merit\s+lists?)\s*$")


def _classify(store, clf, row, today, body="", body_status=None, save_doc=False, quiet=(), alert_on=None):
    verdict = clf.classify(row["title"], row["description"] or "", body,
                           row["end_date"], body_status, today)
    rule = (alert_on or {}).get(row["source_id"])
    if (_NAV_LINK.match(row["title"] or "") and not is_document(row["url"] or "")
            and not (rule and rule.search(row["title"]))):
        verdict.tier = "C"
        verdict.reasons.append("a menu link to the careers section, not an advert: not alerted")
        store.save_verdict(row["id"], verdict, **({"doc_status": body_status, "doc_text": body} if save_doc else {}))
        return verdict
    # alert_only (company pages): the role must be in the title; the description only vetoes
    # postings that ask for a minimum of 3+ years (listing text can mix neighbouring roles)
    is_phd = bool(getattr(rule, "phd", False))
    matched = bool(rule and rule.matches(row))
    if matched and getattr(rule, "exclusive", False) and not is_phd and _MIN_YEARS.search(row["description"] or ""):
        matched = False
    # PhD shortlists and results matter only for a round he applied to (`track:` on its sources)
    outcome = (matched and is_phd and not getattr(rule, "track", None)
               and phd.is_outcome(row["title"] or "", row["description"] or "", row["url"] or ""))
    if outcome:
        matched = False
    if matched:
        # e.g. CTSP announcing a typing-test session: "कौशल परीक्षा" reads as an update elsewhere
        verdict.kind, verdict.tier = "new", "A"
        if is_phd:   # the classifier calls admissions "not a job"; here that's the point
            verdict.reasons = ["PhD admission notice (CSE or institute-wide)"]
        else:
            verdict.reasons.append("this source's notices of this kind are always alerted")
        if getattr(rule, "track", None):
            verdict.reasons.insert(0, f"{TRACK_PREFIX}{rule.track}")
    elif rule and getattr(rule, "exclusive", False):
        # company careers pages: only fresher / junior tech roles are worth a ping
        verdict.tier = "C"
        verdict.reasons.append(
            "a shortlist / result of a round you haven't applied to: kept quietly" if outcome
            else "not a PhD-CSE admission notice: kept quietly" if is_phd
            else "not a fresher/junior tech role: kept on the dashboard only")
    elif verdict.tier == "B" and row["source_id"] in quiet:
        # e.g. a KV walk-in in another state: kept on the dashboard, alerted only if it's a clear match
        verdict.tier = "C"
        verdict.reasons.append("far-away school: only computer posts are alerted")
    if save_doc:
        store.save_verdict(row["id"], verdict, doc_status=body_status, doc_text=body)
    else:
        store.save_verdict(row["id"], verdict)
    return verdict


def read_documents(store, clf, opts: RunOptions, today, quiet=(), alert_on=None) -> Counter:
    rows = store.pending_docs(opts.doc_item_limit, today.isoformat())
    if not rows:
        return Counter()
    print(f"Reading adverts for {len(rows)} items, every page (OCR: {ocr_languages() or 'unavailable'})…")
    deadline = time.monotonic() + opts.doc_time_budget

    def work(row):
        docs = json.loads(row["docs"] or "[]")
        # A notice that's only a link to a detail page: read that page and its PDFs.
        page_url = row["url"] if (not docs and row["url"] and row["url"] != row["notice_url"]) else None
        try:
            text, status = read_item_docs(docs, clf, opts.ocr, page_url=page_url, deadline=deadline,
                                          title=f"{row['title']} {row['description'] or ''}")
        except Exception as e:   # a broken advert is "error" for that notice, not the end of the run
            print(f"  could not read the advert for #{row['id']}: {e!r}")
            text, status = "", "error"
        return row, text, status

    counts = Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row, text, status in pool.map(work, rows):
            if status == "deferred":      # time budget spent: stays pending for the next run
                counts["docs_deferred"] += 1
                continue
            _classify(store, clf, row, today, text, status, save_doc=True, quiet=quiet, alert_on=alert_on)
            counts[f"docs_{status}"] += 1
    store.commit()
    return counts


def _dedupe(store, new_ids) -> int:
    """Same notice reached through two non-district pages (e.g. an institute's
    'careers' and 'news' pages). District notices are never merged: two districts
    posting near-identical titles are two different jobs. Baseline items are checked
    only when they can still alert (tier A, deadline ahead: a new page's open notices
    are sent on its first run), and against 90 days rather than 14, since NIELIT's
    centres repeat headquarters' weeks-old adverts under their own links."""
    today = today_ist()
    fresh = [store.get(i) for i in new_ids]
    fresh = [r for r in fresh if len(r["title"]) >= 25 and (not r["baseline"] or (
        r["tier"] == "A" and r["deadline"] and r["deadline"] >= today.isoformat()))]
    if not fresh:
        return 0
    days = 90 if any(r["baseline"] for r in fresh) else 14
    since = (today - timedelta(days=days)).isoformat()
    recent = store.recent_non_district(since)   # includes items inserted earlier this run
    dups = 0
    for row in fresh:
        candidates = [o for o in recent if o["source_id"] != row["source_id"] and o["id"] < row["id"]]
        if not candidates:
            continue
        match = process.extractOne(row["title"].casefold(), [c["title"].casefold() for c in candidates],
                                   scorer=fuzz.ratio, score_cutoff=97)
        if match:
            store.mark_dup(row["id"], candidates[match[2]]["id"])
            dups += 1
    return dups


def send_alerts(store, tg: Telegram, today) -> int:
    rows = store.alerts_due(today.isoformat())
    if not rows:
        return 0
    if len(rows) > MAX_INDIVIDUAL_ALERTS:
        lines = [f"<b>{len(rows)} matching jobs open right now</b>"]
        lines += [format_line(r, store.source_of(r["source_id"]), today) for r in rows]
        lines.append("\nReply /star_ID, /applied_ID or /hide_ID with the number after #.")
        if tg.send("\n".join(lines)):
            for r in rows:
                store.mark_notified(r["id"])
    else:
        for r in rows:
            if tg.send(format_alert(r, store.source_of(r["source_id"]), today)):
                store.mark_notified(r["id"])
            if tg.live:
                time.sleep(1.1)  # stay under Telegram's per-chat rate limit
    store.commit()
    return len(rows)


def _baseline_note(tg, sources, stats):
    names = ", ".join(s.name for s in sources[:6]) + (" …" if len(sources) > 6 else "")
    tg.send(f"<b>Job Radar: now watching {len(sources)} new source(s)</b>\n"
            f"{names}\nIndexed {stats['items_baseline']} existing notices. "
            "Older notices stay quiet; anything still open that matches was sent above.")
