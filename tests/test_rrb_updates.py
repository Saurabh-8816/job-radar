"""RRB common portal: the board page's "Updates about recruitments" list."""

from pathlib import Path

from radar.models import Source
from radar.parsers import rrb_updates

FIX = Path(__file__).parent / "fixtures" / "rrb_bilaspur_updates.html"
URL = "https://rrb.indianrailways.gov.in/bilaspur"


def test_updates_are_named_by_cen_category_and_date():
    res = rrb_updates.parse(FIX.read_text(encoding="utf-8"), URL, Source(id="rrb", name="RRB", kind="rrb_updates", url=URL))
    assert res.status == "ok" and len(res.items) > 20
    first = res.items[0]
    assert first.title.startswith("RRB CEN ") and "–" in first.title and first.start_date
    assert first.url.startswith("https://rrb.indianrailways.gov.in/getdata?")
    # the same CEN + category link reused on different dates stays separate
    keys = [i.key_hint for i in res.items]
    assert len(keys) == len(set(keys))
    same_link = {}
    for i in res.items:
        same_link.setdefault(i.url, set()).add(i.key_hint)
    assert any(len(v) > 1 for v in same_link.values())


def test_new_cen_notification_is_not_taken_for_a_menu_link():
    from radar.pipeline import _NAV_LINK
    assert not _NAV_LINK.match("Notification") and not _NAV_LINK.match("RRB CEN 06/2026 – Notification (12-12-2026)")
