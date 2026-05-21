"""CLI for DingTalk CalDAV — thin wrapper over DingTalkCalendar.

Env vars:
  DINGTALK_USER       account (e.g. noreply_lijunjie@kupasai.com)
  DINGTALK_PASS       password or app-specific password
  DINGTALK_PRINCIPAL  optional, override principal path (default: auto-discover)
  DINGTALK_BASE       optional, override base url

Usage:
  python caldav_sync.py discover
  python caldav_sync.py sync               # incremental if sync-token cached, else full
  python caldav_sync.py sync --full        # force full re-export
  python caldav_sync.py sync --days-back 30 --days-ahead 365
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from dingtalk_calendar import (
    CalendarInfo,
    DingTalkCalendar,
    DingTalkCalendarError,
)

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
_SAFE_NAME = re.compile(r"[^\w一-鿿\-.]+", re.UNICODE)


# ---------- filesystem helpers ----------

def _safe_dir_name(name: str, fallback: str) -> str:
    n = _SAFE_NAME.sub("_", name).strip("_")
    return n or fallback


def _event_filename(href: str) -> str:
    return _safe_dir_name(href.rsplit("/", 1)[-1].rsplit(".", 1)[0], "event") + ".ics"


def write_calendar_output(
    cal_dir: Path,
    ics_map: dict[str, str],
    removed: Iterable[str] = (),
) -> None:
    """Persist single-event ICS files, then rebuild events.ics + events.json from disk."""
    cal_dir.mkdir(parents=True, exist_ok=True)
    events_dir = cal_dir / "events"
    events_dir.mkdir(exist_ok=True)

    for href, ics in ics_map.items():
        (events_dir / _event_filename(href)).write_text(ics, encoding="utf-8")

    for href in removed:
        f = events_dir / _event_filename(href)
        if f.exists():
            f.unlink()

    # Rebuild combined ICS by stitching VEVENT blocks
    combined = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//caldav_sync.py//EN"]
    all_ics: dict[str, str] = {}
    for f in sorted(events_dir.glob("*.ics")):
        text = f.read_text(encoding="utf-8")
        all_ics[f.name] = text
        for m in re.finditer(r"BEGIN:VEVENT.*?END:VEVENT", text, re.DOTALL):
            combined.append(m.group(0))
    combined.append("END:VCALENDAR")
    (cal_dir / "events.ics").write_text("\n".join(combined), encoding="utf-8")

    try:
        rows = DingTalkCalendar.parse_events(all_ics)
    except DingTalkCalendarError as e:
        print(f"[warn] {e}", file=sys.stderr)
        rows = []
    (cal_dir / "events.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ---------- orchestration ----------

def _client_from_env() -> DingTalkCalendar:
    user = os.environ.get("DINGTALK_USER")
    pwd = os.environ.get("DINGTALK_PASS")
    if not user or not pwd:
        sys.exit("set DINGTALK_USER and DINGTALK_PASS in env")
    return DingTalkCalendar(
        username=user,
        password=pwd,
        base_url=os.environ.get("DINGTALK_BASE", DingTalkCalendar.DEFAULT_BASE),
        principal=os.environ.get("DINGTALK_PRINCIPAL"),
    )


def cmd_discover() -> int:
    with _client_from_env() as c:
        print(f"# principal: {c.principal}")
        print(f"# calendar-home: {c.calendar_home}")
        cals = c.list_calendars()

        OUTPUT_DIR.mkdir(exist_ok=True)
        meta = {
            "base": c.base_url,
            "principal": c.principal,
            "calendar_home": c.calendar_home,
            "calendars": [asdict(x) for x in cals],
        }
        (OUTPUT_DIR / "calendars.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        for x in cals:
            print(f"- {x.displayname}  [{x.href}]  comps={','.join(x.components)}")
        print(f"\nsaved -> {OUTPUT_DIR / 'calendars.json'}")
    return 0


def _sync_one(c: DingTalkCalendar, cal: CalendarInfo, force_full: bool,
              days_back: int, days_ahead: int) -> None:
    slug = _safe_dir_name(cal.displayname, cal.href.strip("/").split("/")[-1])
    cal_dir = OUTPUT_DIR / slug
    cal_dir.mkdir(parents=True, exist_ok=True)
    state_file = cal_dir / ".sync-state.json"

    state: dict = {}
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    prev_token = state.get("sync_token") if not force_full else None
    if prev_token:
        changed, removed, new_token = c.sync_changes(cal, prev_token)
        print(f"[{cal.displayname}] incremental: +{len(changed)} -{len(removed)}")
        write_calendar_output(cal_dir, changed, removed)
    else:
        events = c.fetch_events(cal, days_back, days_ahead)
        print(f"[{cal.displayname}] full: {len(events)} events")
        events_dir = cal_dir / "events"
        if events_dir.exists():
            for f in events_dir.glob("*.ics"):
                f.unlink()
        write_calendar_output(cal_dir, events)
        _, _, new_token = c.sync_changes(cal, cal.sync_token or "")

    state.update(
        sync_token=new_token,
        last_sync=datetime.now(timezone.utc).isoformat(),
        displayname=cal.displayname,
        href=cal.href,
    )
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_sync(force_full: bool, days_back: int, days_ahead: int) -> int:
    OUTPUT_DIR.mkdir(exist_ok=True)
    with _client_from_env() as c:
        for cal in c.list_calendars():
            if cal.components and "VEVENT" not in cal.components:
                print(f"[skip] {cal.displayname} (no VEVENT support)")
                continue
            try:
                _sync_one(c, cal, force_full, days_back, days_ahead)
            except DingTalkCalendarError as e:
                print(f"[error] {cal.displayname}: {e}", file=sys.stderr)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="DingTalk CalDAV CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("discover", help="list calendars under the principal")
    sp = sub.add_parser("sync", help="export events (incremental if possible)")
    sp.add_argument("--full", action="store_true", help="ignore cached sync-token")
    sp.add_argument("--days-back", type=int, default=30)
    sp.add_argument("--days-ahead", type=int, default=365)
    args = p.parse_args()

    if args.cmd == "discover":
        return cmd_discover()
    if args.cmd == "sync":
        return cmd_sync(args.full, args.days_back, args.days_ahead)
    return 1


if __name__ == "__main__":
    sys.exit(main())
