"""PhD admission notices for the owner's own space (sources with group "phd").

He wants a PhD in CSE at the top IITs or IISc. Their admission pages list
everything at once: other programmes (M.Tech, MBA, UG), other departments' brochures,
menus, hostel lists. A link counts as his only when:
  - the title is not housekeeping (hostel, fees, faculty jobs, post-docs, FAQs…);
  - it isn't a round for foreigners, employees or sponsored staff;
  - the title (and the link's file name) don't name another programme, unless they
    also say PhD;
  - no other department, centre or school is named, unless computing is named too;
  - it reads as PhD/research admission, or admission (title, row text, file path: no
    other programme was named, and these are admission pages);
  - the title or file name reads as a notice (notification, brochure, schedule,
    shortlist, result, interview, seats, last date…) or names a round (a year, month,
    semester); a "View Brochure" link may take both from its row.
Notices are found by the page's link text, the row around it and the link's file
name: IIT Guwahati's links say only "Notification", but the file is
"PhD_Admission_Dec_2026.pdf"; IIT Hyderabad's say "View Brochure" in a row naming the
department.
"""

import re
from datetime import date, timedelta
from functools import lru_cache
from urllib.parse import unquote, urlsplit

import yaml

from . import SOURCES_DIR

CALENDAR = SOURCES_DIR / "phd_calendar.yaml"
HEADS_UP_DAYS = 21      # first reminder this long before a window usually opens
CLOSING_DAYS = 7        # and one this long before it usually closes

_HOUSEKEEPING = re.compile(
    r"\b(hostels?|accommodation|fee\s+(structure|details?|payment|circular)|refunds?|convocation|post.?doc\w*|pre.?doc\w*"
    r"|faculty|recruitment|hiring|tenders?|internships?|summer|workshops?|webinars?|placements?|alumni|storybook"
    r"|comics?|seminars?|rankings?|life\s*cycle|contacts?|faqs?|ordinances?|polic(y|ies)|statistics|anti.?ragging"
    r"|medical\s+(exam|certificate|fitness)|project\s+(staff|associate|assistant|positions?|jobs?)"
    r"|new\s+entrants?|orientation|joining|time\s*table|courses?"
    # his own PhD isn't one of these: a scholar's viva or thesis, rules, a bank loan, a portal for
    # students already admitted, an archive of old rounds
    r"|viva(.?voce)?|thesis|synopsis|open\s+defen[cs]e|award\s+of\s+(the\s+)?ph\.?\s?d|rules|regulations?"
    r"|operational\s+guidelines?|loans?|vidya\s*la(k?sh|x)mi|undertaking|freshers?|registration\s+process"
    r"|chang(e|ing)\s+(of\s+|the\s+)?registration|old|previous\s+(advertisements?|cycles?|rounds?)|archives?)\b",
    re.I)
# Rounds he can't use even when they say PhD: for foreigners, employees, sponsored staff.
_NOT_FOR_HIM = re.compile(
    r"\b(foreign\s+nationals?|non.?oci|international|aardo|working\s+professionals?|executive|qip|sponsored"
    r"|external\s+registration|extensive\s+professional\s+experience)\b", re.I)
_OTHER_PROGRAMME = re.compile(
    r"\b(mba|m\.?\s?tech\b(?!\s*\.?\s*\(?\s*r)|m\.?\s?sc\b|jam|b\.?\s?tech|undergraduate|ug|m\.?\s?des|pgdba|ll\.?b"
    r"|ll\.?m|m\.?\s?mgt|m\.?\s?engg?|m\.?\s?a\b|itep|b\.?\s?ed|b\.?\s?sc|ms\.r)\b", re.I)
# Part-time PhD is for people in a job; a call for full-time and part-time is still his.
_PART_TIME = re.compile(r"\bpart.?time\b", re.I)
_FULL_TIME = re.compile(r"\bfull.?time\b|\bregular\b", re.I)
_OTHER_DEPT = re.compile(
    r"\b(aerospace|aeronautic\w*|mechanical|civil|chemical|chem\w*|physics|bio\w*|bsbe|humanities|liberal\s+arts|hss"
    r"|earth\s+sciences?|geo\w*|metallurg\w*|materials?\s+(science|engineering)|design|management|economics|climate"
    r"|heritage|ocean|naval|mining|petroleum|agricultur\w*|architect\w*|energy|environment\w*|nano\w*|textile"
    r"|polymer|food|rural|transport\w*|water|hydro\w*|earthquake|pharma\w*|medical|mathematics|statistics"
    r"|electrical|electronics|ece|eee|cryogenic\w*|astronomy|ceramic|photonics|quantum|space|packaging|paper"
    r"|instrumentation|knowledge\s+systems?|sustainab\w*|interdisciplinary|engineering\s+sciences?)\b", re.I)
# A row naming some unit: IIT Roorkee and IIT Hyderabad post one brochure or result per
# department, centre or school ("Centre for Space Science and Technology", "(GSS)").
_UNIT = re.compile(r"\b(centre|center|school|department|dept|division)\b", re.I)
_UNIT_CODE = re.compile(r"\((?!PhD\b|PHD\b|PG\b|R\b)[A-Z]{2,6}\)")
# "Applied Mathematics & Scientific Computing" is a maths department
_COMPUTING = re.compile(r"computer|(?<!scientific )computing|\bcse?\b|\bcsa\b|\bai\b|artificial\s+intelligence"
                        r"|data\s+science|information\s+tech"
                        # MeitY's Visvesvaraya PhD scheme is for Electronics and IT: CSE counts
                        r"|electronics\s*(and|&)\s*it\b|\bit.?ites\b|visvesvaraya", re.I)
_PHD = re.compile(r"ph\.?\s?d|doctoral|research\s+(programmes?|programs?|admissions?|scholars?|interviews?)"
                  r"|\bm\.?\s?s\.?\s*\(\s*r|by\s+research|mid.?year|\bdddp\b|\brap\b", re.I)
# A notice names something: a document or step of a round, or when the round is. Bare
# "Admissions", "Apply Online", "Online Admissions Portal" are menus and stay quiet.
_NOTICE = re.compile(
    r"notification|notice|advertisement|advt|brochure|schedule|shortlist|short.?listed|selected|selection"
    r"|result|interview|written\s+test|\btests?\b|wait.?list|vacanc|seats?|seat\s+matrix|intake|call\s+letter"
    r"|corrigendum|addendum|extended|extension|last\s+date|deadline|cut.?off|merit|offer|now\s+open|invit", re.I)
_WHEN = re.compile(
    r"\b20\d\d\b|\b(jan(uary)?|jul(y)?|aug(ust)?|dec(ember)?|spring|autumn|winter|monsoon|semester|round|cycle)\b"
    r"|mid.?year", re.I)
_ADMISSION = re.compile(r"\badmissions?\b", re.I)


# What comes after you apply: shortlists, results, interview / test lists, cut-offs. Of use
# only for a round he applied to (its sources get `track:`); otherwise stored quietly.
_OUTCOME = re.compile(
    r"shortlist(?!ing\s+criteria)|short.?listed|\bresults?\b|\bselected\b|selection\s+(schedule|list|process)"
    r"|wait.?list|interview|written\s+test|call\s+letter|cut.?off|merit\s+list|status\s+of|admission\s+report"
    r"|offer\s+(letter|list)|provisional(ly)?\s+(selected|admitted|admission\s+list|list)|selection\s+list"
    r"|document\s+verification", re.I)
# ...unless the same link is about applying: a new round, its brochure, seats, last date
_APPLY = re.compile(
    r"notification|advertisement|advt|brochure|apply\s+online|applications?\s+(are\s+)?(invited|open)"
    r"|last\s+date|extension|extended|vacanc|\bseats?\b|seat\s+matrix|intake|addendum", re.I)


def file_words(url: str, whole_path: bool = False) -> str:
    """The link's last path part as words: ".../PhD_Admission_Dec_2026.pdf" -> "PhD Admission Dec 2026 pdf"
    (or every part of the path)."""
    path = unquote(urlsplit(url or "").path).rstrip("/")
    return re.sub(r"[_\-.+/%]+", " ", path if whole_path else path.rsplit("/", 1)[-1]).strip()


def is_outcome(title: str, description: str = "", url: str = "") -> bool:
    """A shortlist, result or interview list rather than a round to apply to. Folders count:
    IIT Roorkee's results are ".../Spring 2026/Result/CSED_List02.pdf". The link text alone, or
    the file name alone, can say so too: IIT Ropar files a round's shortlist and result under
    the advert's own row ("Advt. for PhD Admission…" -> "PhD_Cycle-4_SAIDE Provisional List.pdf"),
    and IIT Jammu's "Selection list" is ".../PhD Advt DiP_Selection List.pdf"."""
    title = re.sub(r"_+", " ", title or "")
    for words in (title, file_words(url)):
        if _OUTCOME.search(words) and not _APPLY.search(words):
            return True
    near = f"{title} {file_words(url, whole_path=True)} {(description or '')[:100]}"
    return bool(_OUTCOME.search(near) and not _APPLY.search(near))


def is_phd_notice(title: str, description: str = "", url: str = "") -> bool:
    title = re.sub(r"_+", " ", title or "")         # "Contact_Details_regarding_PG_Ph.D._admissions"
    head = f"{title} {file_words(url)}"
    everything = f"{head} {description}"
    if _HOUSEKEEPING.search(head) or _NOT_FOR_HIM.search(head):   # file names too: "...PhD-Rules+Regulations.pdf"
        return False
    if _PART_TIME.search(head) and not _FULL_TIME.search(head):
        return False
    if _OTHER_PROGRAMME.search(head) and not _PHD.search(head):
        return False
    near = f"{head} {description[:100]}"     # the row's own label, not a long paragraph after it
    if (_OTHER_DEPT.search(near) or _UNIT.search(near) or _UNIT_CODE.search(near)) and not _COMPUTING.search(near):
        return False
    # PhD or admission context anywhere, folders included: IIT Guwahati's "Selection Schedule"
    # is .../pg_admission/Dec_2026/Selection_Schedule_Dec_2026.pdf, beside the PhD notification.
    context = f"{everything} {file_words(url, whole_path=True)}"
    if not (_PHD.search(context) or _ADMISSION.search(context)):
        return False
    # the link (or, for "View Brochure"-style links, its row) names a notice or a round
    return bool(_NOTICE.search(head) or _WHEN.search(head) or (_NOTICE.search(description) and _WHEN.search(description)))


# ---- when the forms open ------------------------------------------------------------
# sources/phd_calendar.yaml holds each institute's two usual windows. The panel on the PhD
# tab shows the next one per institute; the digest sends a heads-up before a window opens,
# when it opens and before it closes. An open notice on the tab (with a last date) beats
# the usual dates.

@lru_cache(maxsize=4)
def load_calendar(path=CALENDAR) -> tuple:
    return tuple(yaml.safe_load(path.read_text(encoding="utf-8")) or [])


def _md(text: str, year: int) -> date:
    month, day = (int(x) for x in text.split("-"))
    return date(year, month, day)


def _window(cycle: dict, year: int) -> tuple[date, date, date]:
    """(opens, closes, intake) for the window that opens in `year`."""
    opens = _md(cycle["opens"], year)
    closes = _md(cycle["closes"], year)
    if closes < opens:                                   # IIT Delhi: 1 Dec – 30 Apr
        closes = _md(cycle["closes"], year + 1)
    intake = date(closes.year, int(cycle["month"]), 1)
    if intake <= closes:
        intake = date(closes.year + 1, int(cycle["month"]), 1)
    return opens, closes, intake


def next_window(cycle: dict, today: date) -> tuple[date, date, date]:
    """The cycle's current or next window: the first that hasn't closed yet."""
    for year in (today.year - 1, today.year, today.year + 1):
        w = _window(cycle, year)
        if w[1] >= today:
            return w
    return _window(cycle, today.year + 1)


def _months(cycle: dict) -> str:
    first, last = (_md(cycle[k], 2001).strftime("%b") for k in ("opens", "closes"))
    return first if first == last else f"{first}–{last}"


def _fmt(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def windows(today: date, notice_deadlines: dict | None = None, calendar=None) -> list[dict]:
    """One row per institute for the PhD tab's panel: its next window (open ones first,
    then by opening date), the other round's usual months, and the apply links.
    `notice_deadlines`: {institute key: last date of an open notice on the tab}."""
    notice_deadlines = notice_deadlines or {}
    out = []
    for inst in calendar if calendar is not None else load_calendar():
        row = {"key": inst["key"], "name": inst["name"], "portal": inst.get("portal"), "page": inst.get("page"),
               "note": inst.get("note") or "", "notice_deadline": notice_deadlines.get(inst["key"])}
        if inst.get("rolling"):
            out.append({**row, "status": "rolling", "intake": "Any time", "window": inst["rolling"], "sort": ""})
            continue
        nexts = sorted(((next_window(c, today), c) for c in inst.get("cycles") or []), key=lambda x: x[0][1])
        if not nexts:
            continue
        (opens, closes, intake), cycle = nexts[0]
        status = "open" if opens <= today else "upcoming"
        around = "" if cycle.get("exact") else "around "
        other = [f"{c['intake']}: usually {_months(c)}" for _, c in nexts[1:]]
        out.append({**row, "status": status, "intake": f"{intake.strftime('%B %Y')} intake",
                    "cycle": cycle["intake"], "opens": opens.isoformat(), "closes": closes.isoformat(),
                    "exact": bool(cycle.get("exact")), "basis": cycle.get("basis") or "",
                    "days": ((closes if status == "open" else opens) - today).days,
                    "window": f"{around}{_fmt(opens)} – {_fmt(closes)}", "other": "; ".join(other),
                    "sort": (closes if status == "open" else opens).isoformat()})
    order = {"open": 0, "upcoming": 1, "rolling": 2}
    return sorted(out, key=lambda r: (order[r["status"]], r["sort"]))


def heads_up(store, today: date, calendar=None) -> list[str]:
    """Digest lines for windows that open within 3 weeks, opened, or close within a week.
    Each stage is sent once per window (remembered in the meta table); when several are
    due at once (first digest mid-window) only the latest is sent."""
    lines = []
    for inst in calendar if calendar is not None else load_calendar():
        for cycle in inst.get("cycles") or []:
            opens, closes, intake = next_window(cycle, today)
            to_open, to_close = (opens - today).days, (closes - today).days
            stages = [s for s, due in (("soon", 0 < to_open <= HEADS_UP_DAYS), ("open", to_open <= 0),
                                       ("closing", to_open <= 0 and to_close <= CLOSING_DAYS)) if due]
            if not stages:
                continue
            keys = {s: f"phd_cal:{inst['key']}:{intake.isoformat()[:7]}:{s}" for s in ("soon", "open", "closing")}
            stage = stages[-1]
            if store.get_meta(keys[stage]):
                continue
            for s in ("soon", "open", "closing")[: ("soon", "open", "closing").index(stage) + 1]:
                store.set_meta(keys[s], today.isoformat())
            around = "" if cycle.get("exact") else "around "
            what = f"<b>{inst['name']}</b> PhD, {cycle['intake']} {intake.year}"
            link = f' · <a href="{inst["portal"]}">apply</a>' if inst.get("portal") else ""
            if stage == "soon":
                lines.append(f"📅 {what}: forms usually open {around}{_fmt(opens)} (in {to_open} days). "
                             f"Keep your GATE/NET score, MCA marksheets and SOP ready{link}")
            elif stage == "open":
                lines.append(f"🟢 {what}: the window is usually open now, {around}{_fmt(opens)} – {_fmt(closes)}. "
                             f"The exact notice comes here the moment it's posted{link}")
            else:
                lines.append(f"⏳ {what}: usually closes {around}{_fmt(closes)} (in {max(to_close, 0)} days). Applied yet?{link}")
    return lines


def institute_of(source_id: str, calendar=None) -> str | None:
    """'phd-iit-bombay-cse' -> 'iit-bombay'."""
    keys = sorted((i["key"] for i in (calendar if calendar is not None else load_calendar())), key=len, reverse=True)
    return next((k for k in keys if (source_id or "").startswith(f"phd-{k}")), None)
