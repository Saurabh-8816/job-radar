"""The dashboard web app: data built into the page, installable-app files beside it,
and the bot understanding the app's "sync" links."""

import json
import re

from conftest import TODAY, district_source

from radar import commands, dashboard
from radar.classify import Verdict
from radar.models import Item
from radar.store import Store


def _store(tmp_path):
    store = Store(tmp_path / "d.db")
    src = district_source("Durg")
    store.sync_source(src)
    item = Item(source_id=src.id, title="Recruitment of Assistant Programmer", url="https://x/ap.pdf",
                notice_url=src.url, docs=[("View", "https://x/ap.pdf")], end_date="2026-11-10")
    row_id = store.insert_item(item, baseline=False)
    store.save_verdict(row_id, Verdict("new", "A", ["Assistant Programmer"], ["advert p.2: …MCA…"], "2026-11-10"))
    store.set_meta("bot_username", "my_radar_bot")
    store.commit()
    return store, row_id


def test_app_page_has_data_and_install_files(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    out = dashboard.build(store, tmp_path / "site")
    html = out.read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))
    item = data["items"][0]
    assert item["id"] == row_id and item["tier"] == "A" and item["at"] and item["open"] == 1
    assert item["f"] == ["it"] and data["fields"]["it"] and data["sources"][item["s"]][2] == "CG districts"
    assert "__SITE__" not in html and "__DATA__" not in html
    assert data["health"]["total"] == 1
    for name in ("manifest.webmanifest", "sw.js", "icon-192.png", "icon-512.png", "icon-maskable-512.png"):
        assert (tmp_path / "site" / name).exists(), name
    sw = (tmp_path / "site" / "sw.js").read_text(encoding="utf-8")
    assert "__VERSION__" not in sw and data["updated"] in sw     # new cache per build
    manifest = json.loads((tmp_path / "site" / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert {i["sizes"] for i in manifest["icons"]} >= {"192x192", "512x512"}


def test_a_title_cannot_break_out_of_the_data_block(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    store.db.execute("UPDATE items SET title=? WHERE id=?", ("Post </script><script>alert(1)</script>", row_id))
    html = dashboard.build(store, tmp_path / "site").read_text(encoding="utf-8")
    assert "</script><script>alert(1)" not in html


def test_app_sync_links_work_as_bot_commands():
    for text, verb, item in (("/start star_12", "star", "12"), ("/start applied_7", "applied", "7"),
                             ("/hide_3", "hide", "3"), ("/start unhide_44", "unhide", "44")):
        m = commands._CMD.match(text)
        assert m and m.group(1) == verb and m.group(2) == item, text
    assert commands._CMD.match("/start") is None


def _data(html):
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))


def test_the_public_page_says_nothing_about_the_owner(tmp_path, monkeypatch):
    """Anyone can open the page: no saved/applied/hidden jobs, no applications, no profile reasons."""
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    src_id = store.db.execute("SELECT source_id FROM items WHERE id=?", (row_id,)).fetchone()[0]
    monkeypatch.setattr(dashboard, "_tracked", lambda: {src_id: ("CSPC 2026 DEO", re.compile("Programmer"))})
    store.db.execute("UPDATE items SET reasons=? WHERE id=?",
                     (json.dumps(["your application: CSPC 2026 DEO", "other-domain post", "advert p.2: …MCA…"]), row_id))
    store.set_user_status(row_id, "applied")
    html = dashboard.build(store, tmp_path / "site").read_text(encoding="utf-8")
    item = _data(html)["items"][0]
    assert item["rec"] == 1                               # the recruitment can still be followed as one
    assert item["why"] == ["advert p.2: …MCA…"]
    assert "status" not in item and "reasons" not in item and "bot" not in _data(html)
    for private in ("CSPC 2026 DEO", "your application", "your profile", "your laptop", "my_radar_bot"):
        assert private not in html, private


def test_a_notice_whose_link_changes_daily_is_listed_once(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    src = store.db.execute("SELECT source_id, notice_url FROM items WHERE id=?", (row_id,)).fetchone()
    again = store.insert_item(Item(source_id=src[0], title="Recruitment of  Assistant Programmer", url="https://x/ap.pdf?t=2",
                                   notice_url=src[1], end_date="2026-11-10"), baseline=False)
    store.save_verdict(again, Verdict("new", "A", [], [], "2026-11-10"))
    items = _data(dashboard.build(store, tmp_path / "site").read_text(encoding="utf-8"))["items"]
    assert [i["id"] for i in items] == [row_id]


def test_tags_are_worked_out_once(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    dashboard.build(store, tmp_path / "site")
    monkeypatch.setattr(dashboard.audience, "tags", lambda *a: (_ for _ in ()).throw(AssertionError("read again")))
    assert _data(dashboard.build(store, tmp_path / "site").read_text(encoding="utf-8"))["items"][0]["f"] == ["it"]


def test_the_owners_space_keeps_applications_status_and_bot_sync(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, row_id = _store(tmp_path)
    src_id = store.db.execute("SELECT source_id FROM items WHERE id=?", (row_id,)).fetchone()[0]
    monkeypatch.setattr(dashboard, "_tracked", lambda: {src_id: ("CSPC 2026 DEO", re.compile("Programmer"))})
    store.db.execute("UPDATE items SET reasons=? WHERE id=?", (json.dumps(["your application: CSPC 2026 DEO"]), row_id))
    store.set_user_status(row_id, "starred")
    dashboard.build(store, tmp_path / "site")
    html = (tmp_path / "site" / "me" / "index.html").read_text(encoding="utf-8")
    data = _data(html)
    item = data["items"][0]
    assert data["bot"] == "my_radar_bot" and item["status"] == "starred" and item["area"] == "CG districts"
    assert item["track"] == "CSPC 2026 DEO" and item["pin"] is True
    assert 'id="pins"' in html and "My applications" in html and "noindex" in html


def test_the_two_spaces_do_not_clear_each_others_offline_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "today_ist", lambda: TODAY)
    store, _ = _store(tmp_path)
    dashboard.build(store, tmp_path / "site")
    public, mine = ((tmp_path / "site" / p / "sw.js").read_text(encoding="utf-8") for p in (".", "me"))
    assert "__SPACE__" not in public + mine
    name = lambda sw: re.search(r'const CACHE = "(.+?)"', sw).group(1)                  # noqa: E731
    old = lambda sw: re.compile(re.search(r"const OLD = /(.+?)/;", sw).group(1))        # noqa: E731
    assert old(public).search(name(public)) and not old(public).search(name(mine))
    assert old(mine).search(name(mine)) and not old(mine).search(name(public))
