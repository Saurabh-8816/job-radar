"""Laptop relay → inbox file → GitHub run, with the network and clock stubbed out."""

import pytest
from conftest import TODAY

from radar import digest, pipeline, relay
from radar.fetch import Response
from radar.models import Source
from radar.store import Store

VYAPAM = Source(id="cg-vyapam", name="CG Vyapam", kind="watch", url="https://vyapamcg.cgstate.gov.in/",
                state="CG", group="cg-state", filter_jobs=True, runner="local")


def page(n):
    rows = "".join(f'<li><a href="/Post?PostID=AP{i}">Recruitment of Assistant Programmer, advt {i}</a></li>'
                   for i in range(n))
    return f"<html><body><ul>{rows}<li><a href='/about'>About us</a></li></ul></body></html>"


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(relay, "INBOX", tmp_path / "inbox")
    monkeypatch.setattr(relay, "CACHE", tmp_path / "relay_cache.json")
    monkeypatch.setattr(pipeline, "today_ist", lambda: TODAY)
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, runner=None: [])  # GitHub reaches nothing itself
    monkeypatch.setattr(relay, "read_item_docs", lambda *a, **kw: ("", "none"))      # no detail-page fetches
    for var in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(var, raising=False)
    db = tmp_path / "jobs.db"

    def laptop(html=None, error=None):
        resp = (lambda u: Response(u, True, 200, text=html)) if html else (lambda u: Response(u, False, error=error))
        monkeypatch.setattr(relay, "fetch_many", lambda urls, **kw: {u: resp(u) for u in urls})
        return relay.collect(db, push=False, sources=[VYAPAM], ocr=False)

    def github():
        return pipeline.run(pipeline.RunOptions(read_docs=False, build_site=False, db_path=db, runner="cloud"))

    return laptop, github, db


def test_first_contact_is_indexed_silently(env):
    laptop, github, db = env
    path = laptop(page(5))
    assert path.exists()
    stats = github()
    assert stats["inbox_files"] == 1 and stats["items_baseline"] == 5 and stats["alerts"] == 0
    assert not path.exists()                          # consumed and deleted
    assert Store(db).get_meta("relay_last")


def test_new_posts_found_by_laptop_alert_from_github(env, capsys):
    laptop, github, db = env
    laptop(page(5))
    github()
    capsys.readouterr()
    path = laptop(page(7))                            # two new posts on Vyapam
    import json
    shipped = json.loads(path.read_text(encoding="utf-8"))["sources"][0]["items"]
    assert len(shipped) == 2                          # only what GitHub doesn't already have
    stats = github()
    out = capsys.readouterr().out
    assert stats["items_new"] == 2 and stats["alerts"] == 2
    assert "advt 5" in out and "advt 6" in out


def test_laptop_does_not_reship_before_github_ingests(env):
    laptop, github, db = env
    laptop(page(5))
    github()
    laptop(page(6))                                   # ships advt 5
    second = laptop(page(6))                          # GitHub hasn't run yet
    import json
    assert json.loads(second.read_text(encoding="utf-8"))["sources"][0]["items"] == []


def test_laptop_failure_is_reported_for_health(env):
    laptop, github, db = env
    laptop(error="ConnectTimeout")
    github()
    row = Store(db).source_of("cg-vyapam")
    assert row["consecutive_failures"] == 1 and "from laptop" in row["last_error"]


def test_laptop_never_modifies_the_shared_database(env):
    laptop, github, db = env
    laptop(page(3))
    github()
    before = db.read_bytes()
    laptop(page(4))
    assert db.read_bytes() == before                  # a changed jobs.db would block `git pull`


def test_laptop_takes_over_sources_github_cannot_reach(monkeypatch, tmp_path):
    from radar.models import Source
    durg = Source(id="cg-durg-recruitment", name="Durg district", kind="s3waas",
                  url="https://durg.gov.in/en/notice_category/recruitment/", group="district")
    korba = Source(id="cg-korba-recruitment", name="Korba district", kind="s3waas",
                   url="https://korba.gov.in/en/notice_category/recruitment/", group="district")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, runner=None: [durg, korba])
    monkeypatch.setattr(relay, "load_sources",
                        lambda runner=None: [VYAPAM] if runner == "local" else [durg, korba])
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: {
        u: (Response(u, False, error="ConnectTimeout") if "durg" in u else Response(u, True, 200, text="<p>No notices found</p>"))
        for u in urls})
    db = tmp_path / "jobs.db"
    pipeline.run(pipeline.RunOptions(read_docs=False, build_site=False, db_path=db, runner="cloud", dry_run=True))
    picked = [s.id for s in relay.select_sources(db)]
    assert picked == ["cg-vyapam", "cg-durg-recruitment"]          # Korba works from GitHub: not relayed

    store = Store(db)
    assert store.cloud_streaks()["cg-durg-recruitment"] == 1
    store.close()


def test_blocked_sites_get_only_a_quick_retry(monkeypatch, tmp_path):
    from radar.models import Source
    durg = Source(id="cg-durg-recruitment", name="Durg district", kind="s3waas",
                  url="https://durg.gov.in/en/notice_category/recruitment/", group="district")
    monkeypatch.setattr(pipeline, "load_sources", lambda only=None, runner=None: [durg])
    calls = []
    monkeypatch.setattr(pipeline, "fetch_many", lambda urls, **kw: calls.append((list(urls), kw)) or {
        u: Response(u, False, error="ConnectTimeout") for u in urls})
    db = tmp_path / "jobs.db"
    for _ in range(4):
        pipeline.run(pipeline.RunOptions(read_docs=False, build_site=False, db_path=db, runner="cloud", dry_run=True))
    last_run = calls[-2:]                                      # (normal batch, quick-retry batch)
    assert last_run[0][0] == [] and last_run[1][0] == [durg.url]
    assert last_run[1][1]["timeout"] == 8 and last_run[1][1]["retries"] == 0


def test_digest_warns_when_laptop_is_silent(tmp_path):
    text, _ = digest.build(Store(tmp_path / "d.db"), today=TODAY)
    assert "laptop hasn't checked in" in text


def test_push_retries_a_locked_index_and_sends_leftover_files(monkeypatch, tmp_path):
    import os
    import subprocess
    inbox = tmp_path / "data" / "inbox"
    inbox.mkdir(parents=True)
    new, unsent, ancient = (inbox / f"relay-x-{n}.json" for n in ("3", "2", "1"))
    for f in (new, unsent, ancient):
        f.write_text("{}", encoding="utf-8")
    os.utime(ancient, (0, 0))
    monkeypatch.setattr(relay, "ROOT", tmp_path)
    monkeypatch.setattr(relay, "INBOX", inbox)
    monkeypatch.setattr(relay.time, "sleep", lambda s: None)
    calls, locked = [], [128, 0]

    def git(*args):
        calls.append(args)
        code = locked.pop(0) if args[0] == "add" and locked else 0
        return subprocess.CompletedProcess(args, code, "", "index.lock exists" if code else "")

    monkeypatch.setattr(relay, "_git", git)
    relay._push(new)
    assert [c[0] for c in calls] == ["add", "add", "commit", "push"]
    assert calls[-2][-2:] == ("data/inbox/relay-x-2.json", "data/inbox/relay-x-3.json")


def test_only_push_runs_get_a_watchdog(env, monkeypatch):
    started = []
    monkeypatch.setattr(relay, "_watchdog", lambda: started.append(1))
    monkeypatch.setattr(relay, "_collect", lambda *a, **kw: None)
    relay.collect(push=False)
    assert not started
    relay.collect(push=True)
    assert started == [1]


def test_sites_take_turns_for_reading_slots():
    rows = [{"source_id": "rrb", "n": n} for n in range(3)] + [{"source_id": "upsc", "n": 0}, {"source_id": "esic", "n": 0}]
    assert [(r["source_id"], r["n"]) for r in relay._take_turns(rows)] == [
        ("rrb", 0), ("upsc", 0), ("esic", 0), ("rrb", 1), ("rrb", 2)]


def test_short_list_from_github_knows_the_same_notices(tmp_path, monkeypatch):
    import gzip
    import sqlite3

    full = tmp_path / "jobs.db"
    store = Store(full)
    store.db.execute("INSERT INTO sources (id, baselined, cloud_fail_streak) VALUES ('upsc', 1, 2)")
    store.db.commit()
    db = sqlite3.connect(full)
    cols = [r[1] for r in db.execute("PRAGMA table_info(items)") if r[3] and r[4] is None and not r[5]]
    row = {**dict.fromkeys(cols, "x"), "source_id": "upsc", "key": "upsc-advt:15-2026"}
    db.execute(f"INSERT INTO items ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    db.commit()
    small = tmp_path / "relay.db"
    small.write_bytes(gzip.decompress(relay.save_relay_state(full, tmp_path / "relay.db.gz").read_bytes()))
    assert relay._read_state(small, ["upsc"]) == relay._read_state(full, ["upsc"]) == (
        {relay._digest("upsc-advt:15-2026")}, {"upsc"})
    assert relay.cloud_blocked_ids(small) == {"upsc"}


def test_failed_list_download_falls_back_to_the_last_copy(tmp_path, monkeypatch):
    def down(*a, **k):
        raise relay.requests.ConnectionError("slow")
    monkeypatch.setattr(relay.requests, "get", down)
    monkeypatch.setattr(relay, "RELAY_DB", tmp_path / "relay.db")
    assert relay.load_state() == relay.DEFAULT_DB
    (tmp_path / "relay.db").write_bytes(b"")
    assert relay.load_state() == tmp_path / "relay.db"


def _blocked_db(tmp_path, rows):
    """rows: id -> (last_run, last_ok, laptop_run, GitHub failures in a row), times as hours ago."""
    from datetime import timedelta

    from radar.textutil import now_ist
    ago = lambda h: None if h is None else (now_ist() - timedelta(hours=h)).isoformat(timespec="seconds")
    db = tmp_path / "jobs.db"
    store = Store(db)
    for sid, (run, ok, laptop, streak) in rows.items():
        store.db.execute("INSERT INTO sources (id, last_run, last_ok, laptop_run, cloud_fail_streak, last_status) "
                         "VALUES (?,?,?,?,?,'failed')", (sid, ago(run), ago(ok), ago(laptop), streak))
    store.close()
    return db


def _bulk(monkeypatch, ids, every_hours=6):
    srcs = [Source(id=i, name=i, kind="watch", url=f"https://{i}.gov.in/", group="central", every_hours=every_hours) for i in ids]
    monkeypatch.setattr(relay, "load_sources", lambda runner=None: [VYAPAM] if runner == "local" else srcs)


def test_githubs_failed_try_does_not_count_as_a_check(monkeypatch, tmp_path):
    # 12 Dec 2026: GitHub failed on 369 sites at 20:20; the laptop's next three runs skipped them all.
    db = _blocked_db(tmp_path, {"cisf": (0.2, 240, None, 90), "itbp": (0.2, 240, 20, 90),
                                "done": (0.2, 2, 2, 90), "refused": (0.2, 240, 2, 90), "fine": (1, 1, None, 0)})
    _bulk(monkeypatch, ["cisf", "itbp", "done", "refused", "fine"])
    assert [s.id for s in relay.select_sources(db)] == ["cg-vyapam", "cisf", "itbp"]


def test_dead_sites_go_last_and_once_a_day(monkeypatch, tmp_path):
    old = 24 * 40
    db = _blocked_db(tmp_path, {"never-a": (1, None, None, 90), "never-b": (1, None, 8, 90), "gone": (1, old, 30, 90),
                                "alive-a": (1, 50, 9, 90), "alive-b": (1, 40, 8, 90)})
    _bulk(monkeypatch, ["never-a", "never-b", "gone", "alive-a", "alive-b"])
    picked = relay.select_sources(db)
    assert [s.id for s in picked] == ["cg-vyapam", "alive-a", "alive-b", "never-a", "gone"]
    assert {s.every_hours for s in picked[1:]} == {6}          # GitHub gets the source as configured
    monkeypatch.setattr(relay, "SITE_LIMIT", 3)
    assert [s.id for s in relay.select_sources(db)][:3] == ["cg-vyapam", "alive-a", "alive-b"]
    assert len(relay.select_sources(db)) == 4
    monkeypatch.setattr(relay, "SITE_LIMIT", 1)
    assert [s.id for s in relay.select_sources(db)] == ["cg-vyapam", "alive-a"]


def test_laptop_tries_are_recorded_and_sent_back_to_it(env, tmp_path):
    import gzip
    laptop, github, db = env
    laptop(error="ConnectTimeout")
    github()
    small = tmp_path / "relay.db"
    small.write_bytes(gzip.decompress(relay.save_relay_state(db, tmp_path / "relay.db.gz").read_bytes()))
    last_ok, tried = relay._checks(small)
    assert last_ok == {} and set(tried) == {"cg-vyapam"}
    laptop(page(2))
    github()
    last_ok, tried = relay._checks(db)
    assert set(last_ok) == set(tried) == {"cg-vyapam"}


def test_a_list_saved_by_an_older_version_still_works(monkeypatch, tmp_path):
    import sqlite3
    db = tmp_path / "relay.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE sources (id TEXT, baselined INT, cloud_fail_streak INT, last_status TEXT, last_run TEXT)")
    c.execute("INSERT INTO sources VALUES ('cisf', 1, 5, 'failed', '2026-12-12T20:20:00+05:30')")
    c.commit()
    c.close()
    _bulk(monkeypatch, ["cisf"])
    assert [s.id for s in relay.select_sources(db)] == ["cg-vyapam", "cisf"]
