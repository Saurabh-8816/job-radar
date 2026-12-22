"""Dashboard web app: site/index.html with the data built in, plus what makes it an
installable app (manifest, service worker, icons). Opens from disk as a plain page;
served over https (GitHub Pages) it installs on a phone and works offline.

There are two spaces:
- site/        for any job seeker. Each visitor's choices, saved jobs and applications stay
               on their own phone, and nothing about the owner goes into it.
- site/me/     the owner's own: profile.yaml matches (CS/IT), the recruitments they applied
               to, and sync with their Telegram bot. Not linked from the other space, but
               GitHub Pages is public, so anyone who knows the address can open it."""

import json
import os
import re
import shutil
from datetime import timedelta
from pathlib import Path

from . import SITE_DIR, audience, phd
from .models import TRACK_PREFIX
from .notify import Telegram
from .sources import load_sources
from .textutil import now_ist_iso, today_ist

TEMPLATES = Path(__file__).parent / "templates"
TEMPLATE = TEMPLATES / "dashboard.html"
STATIC = TEMPLATES / "static"
MINE = TEMPLATES / "mine"        # the owner's space: its page and manifest
SITE_URL = os.environ.get("SITE_URL", "https://saurabh-8816.github.io/job-radar/")   # for link previews and "Share this app"
WINDOW_DAYS = 120       # strong matches and followed recruitments
UPDATE_DAYS = 60        # results, date changes…
CLOSED_DAYS = 30        # how long a closed job stays findable
OTHER_DAYS = 21         # notices that don't read like an advert (menu links, news): "All" only
UNHEALTHY_SHOWN = 60

AREA = {
    "district": "CG districts", "cg-state": "CG state", "central": "Central govt",
    "academic": "Institutes", "psu": "PSUs & banks", "state-board": "State boards",
    "aggregator": "Job portals", "kv": "Kendriya Vidyalayas", "corporate": "Corporate",
    "phd": "PhD admissions",     # the owner's own space only
}


def _tracked() -> dict:
    """source id -> (label, title pattern) for recruitments the owner applied to."""
    return {s.id: (s.track, re.compile(s.alert_on or ".", re.I))      # PhD pages: every notice of the round
            for s in load_sources(None, runner=None) if s.track and (s.alert_on or s.group == "phd")}


def _track_of(r, tracked) -> str:
    label, rule = tracked.get(r["source_id"], (None, None))
    return label if label and rule.search(r["title"] or "") else ""


def _tags(store, r) -> dict:
    """audience.tags of one notice, worked out once and kept (reading every advert again
    on each run would take minutes)."""
    body, text = r["doc_text"] or "", f"{r['title']} {r['description'] or ''}"[:500]
    employer = "" if r["grp"] == "aggregator" else r["source_name"] or ""
    key = f"{audience.VERSION}:{len(text)}:{len(body)}"
    kept = json.loads(r["tags"] or "{}")
    if kept.get("k") == key:
        return kept
    tags = {"k": key, **audience.tags(text, body, employer)}
    store.save_tags(r["id"], json.dumps(tags))
    return tags


def _unique(rows) -> list:
    """One row per notice. Some sites give the same notice a new link every day; the first
    one found is kept, so its number and "found" date don't change."""
    first = {}
    for r in sorted(rows, key=lambda r: r["id"]):
        first.setdefault((r["source_id"], re.sub(r"\W+", " ", r["title"].lower()).strip(), r["deadline"]), r)
    return sorted(first.values(), key=lambda r: r["first_seen"] or "", reverse=True)


def _fields(tags: dict, r) -> tuple[list, list]:
    """Title fields and advert fields, with the radar's own (much finer) reading of
    computing adverts on top."""
    named, inside = list(tags["t"]), list(tags["b"])
    computing = any("computing" in x for x in json.loads(r["reasons"] or "[]"))
    if r["tier"] == "A" and "it" not in named and ("it" in inside or computing or r["grp"] == "corporate"):
        named.append("it")
        inside = [f for f in inside if f != "it"]
    return named, inside


def build(store, out_dir: Path = SITE_DIR) -> Path:
    """Both spaces. Returns the page for new users."""
    build_mine(store, out_dir / "me")
    return build_public(store, out_dir)


def build_mine(store, out_dir: Path) -> Path:
    today = today_ist()
    tracked = _tracked()
    since = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    items, phd_open = [], {}
    for r in store.dashboard_rows(since, today.isoformat()):
        reasons = json.loads(r["reasons"] or "[]")
        if r["grp"] == "phd" and r["tier"] == "A" and r["deadline"] and r["deadline"] >= today.isoformat():
            inst = phd.institute_of(r["source_id"])     # an open notice's last date beats the usual window
            if inst and r["deadline"] > phd_open.get(inst, ""):
                phd_open[inst] = r["deadline"]
        items.append({
            "id": r["id"], "title": r["title"], "desc": (r["description"] or "")[:300],
            "url": r["url"], "page": r["notice_url"], "docs": json.loads(r["docs"] or "[]")[:6],
            "source": r["source_name"], "district": r["district"], "state": r["state"],
            "area": "Aggregator" if r["grp"] == "aggregator" else AREA.get(r["grp"], r["grp"] or "Other"),
            "deadline": r["deadline"], "seen": (r["first_seen"] or "")[:10], "at": r["first_seen"] or "",
            "kind": r["kind"], "tier": r["tier"], "matched": json.loads(r["matched"] or "[]")[:8],
            "reasons": reasons, "doc": r["doc_status"], "status": r["user_status"] or "",
            # track: every notice of an applied-for recruitment, history included (My applications tab);
            # pin: only those found after tracking was switched on, pinned until the owner dismisses them
            "track": _track_of(r, tracked), "pin": any(x.startswith(TRACK_PREFIX) for x in reasons),
        })
    data = {"updated": now_ist_iso(), "bot": bot_username(store), "health": _health(store), "items": items,
            "phd_calendar": phd.windows(today, phd_open)}
    return _write(out_dir, MINE / "index.html", data, "job-radar-me", MINE / "manifest.webmanifest")


def _write(out_dir: Path, template: Path, data: dict, space: str, manifest: Path | None = None) -> Path:
    """The page with its data, and the files that make it an installable app."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    html = template.read_text(encoding="utf-8").replace("__SITE__", SITE_URL).replace("__DATA__", payload.replace("</", "<\\/"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.html"
    out.write_text(html, encoding="utf-8")
    for f in STATIC.iterdir():
        if f.name == "sw.js":   # a new cache name per build, so phones pick up the new page
            (out_dir / f.name).write_text(f.read_text(encoding="utf-8").replace("__VERSION__", data["updated"])
                                          .replace("__SPACE__", space), encoding="utf-8")
        else:
            shutil.copyfile(manifest if manifest and f.name == manifest.name else f, out_dir / f.name)
    return out


def build_public(store, out_dir: Path) -> Path:
    today = today_ist()
    ago = lambda days: (today - timedelta(days=days)).isoformat()   # noqa: E731
    tracked, now = _tracked(), today.isoformat()
    items, sources, index = [], [], {}
    for r in _unique(store.dashboard_rows(ago(WINDOW_DAYS), now)):
        if r["grp"] == "phd":    # the owner's PhD-CSE watch, not jobs
            continue
        seen, title, deadline = (r["first_seen"] or "")[:10], r["title"] or "", r["deadline"]
        followed = bool(_track_of(r, tracked))
        opening = r["kind"] == "new" and audience.is_opening(title, deadline, seen, now, ago(audience.NEW_FOR_DAYS))
        closed = bool(deadline and deadline < now)
        oldest = ago(UPDATE_DAYS if r["kind"] == "update" else CLOSED_DAYS if closed else OTHER_DAYS)
        if not (opening or followed or (r["tier"] == "A" and not closed) or (deadline if closed else seen) >= oldest):
            continue
        if r["source_id"] not in index:
            index[r["source_id"]] = len(sources)
            sources.append([r["source_name"], r["state"] or "", AREA.get(r["grp"], r["grp"] or "Other"),
                            r["district"] or "", r["notice_url"]])
        src = index[r["source_id"]]
        tags = _tags(store, r)
        named, inside = _fields(tags, r)
        item = {
            "id": r["id"], "title": audience.clean_title(title), "s": src, "at": (r["first_seen"] or "")[:16], "tier": r["tier"],
            "url": r["url"] if r["url"] != r["notice_url"] else "",
            "page": r["notice_url"] if r["notice_url"] != sources[src][4] else "",
            "desc": "" if (r["description"] or "") in title else (r["description"] or "")[:200],
            "docs": [d for d in json.loads(r["docs"] or "[]")[:6] if d[1] != r["url"]],
            "deadline": deadline, "upd": int(r["kind"] == "update"),
            "open": int(opening), "only": audience.limited_to(title), "vague": int(audience.is_vague(title)),
            "f": named, "b": inside, "q": tags["q"],
            "matched": json.loads(r["matched"] or "[]")[:6] if r["tier"] == "A" else [],
            "why": [x for x in json.loads(r["reasons"] or "[]") if x.startswith("advert p.")][:2],
            "doc": r["doc_status"] if r["doc_status"] in ("ocr", "unreadable") else "",
            "rec": int(followed),       # notices of one recruitment, shown together to whoever applied
        }
        items.append({k: v for k, v in item.items() if v or k in ("id", "s")})
    store.commit()              # the tags worked out above
    data = {"updated": now_ist_iso(), "site": SITE_URL, "health": _health(store), "fields": audience.FIELDS,
            "levels": audience.LEVELS, "sources": sources, "items": items}
    return _write(out_dir, TEMPLATE, data, "job-radar")


def bot_username(store) -> str | None:
    """For the app's "sync to bot" links (t.me/<bot>?start=star_12). Asked once, then kept."""
    name = store.get_meta("bot_username")
    if not name:
        name = Telegram(dry_run=True).username()   # dry_run: no "not configured" warning here
        if name:
            store.set_meta("bot_username", name)
            store.commit()
    return name


def _health(store) -> dict:
    counts = store.source_counts()
    unhealthy = []
    for s in store.unhealthy_sources()[:UNHEALTHY_SHOWN]:
        if s["note"]:
            problem = s["note"]
        else:
            problem = f"{s['last_error'] or s['last_status']} · {s['consecutive_failures']} checks in a row"
        unhealthy.append({"name": s["name"], "url": s["url"], "problem": problem})
    return {"total": counts["total"] or 0, "healthy": counts["healthy"] or 0, "failed": counts["failed"] or 0,
            "relay_last": store.get_meta("relay_last"), "unhealthy": unhealthy}
