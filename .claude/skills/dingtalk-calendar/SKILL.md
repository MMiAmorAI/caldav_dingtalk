---
name: dingtalk-calendar
description: Fetch, sync, and export DingTalk (钉钉) calendar events via the CalDAV protocol. Use when the user wants to read their 钉钉 calendar, list calendars, export events to ICS, sync schedules to local files, query agenda for a date range, or parse DingTalk meeting metadata (attendees, RRULE, all-day flags). Triggers on phrases like "钉钉日历", "DingTalk calendar", "导出日程", "sync calendar", "我的会议", "CalDAV 钉钉".
---

# DingTalk Calendar (CalDAV)

This skill connects to `calendar.dingtalk.com` over CalDAV and gives you the user's calendars and events.

## When to use

- User asks to read / list / export their **DingTalk calendar** (钉钉日历).
- User wants to **sync** DingTalk events into local ICS / JSON files.
- User asks "today's meetings", "this week's schedule", or queries a date range against their DingTalk account.
- User wants to **parse** attendees, recurrence rules, or all-day flags from DingTalk events.

Do **not** use this for non-DingTalk CalDAV servers (Google, iCloud, Outlook) — those work but the README only documents DingTalk-specific auth quirks.

## Prerequisites

The user must export these env vars **before** invoking commands:

```bash
export DINGTALK_USER="<dingtalk email / phone>"
export DINGTALK_PASS="<钉钉日历专用密码>"   # NOT the login password — generate in 钉钉 → 日历设置 → 第三方接入
```

Optional:
```bash
export DINGTALK_PRINCIPAL="/dav/users/u_xxxxx"   # skip auto-discovery
export DINGTALK_BASE="https://calendar.dingtalk.com"
```

If creds aren't set, the CLI exits with a clear message — surface that to the user and ask them to set it up.

## How to invoke

After `pip install .` from the repo root, two equivalent entry points are available:

```bash
# Installed CLI (preferred — single binary):
dingtalk-calendar discover
dingtalk-calendar sync                    # incremental if sync-token cached
dingtalk-calendar sync --full             # ignore sync-token, redo full export
dingtalk-calendar sync --days-back 30 --days-ahead 365

# Or via the source script (no install):
python caldav_sync.py discover
python caldav_sync.py sync
```

Both write to `./output/` in the current working directory:

```
output/
├── calendars.json                    # principal + calendar-home + every calendar collection
└── <calendar-displayname>/
    ├── events/<uid>.ics              # one file per VEVENT
    ├── events.ics                    # merged VCALENDAR
    ├── events.json                   # structured rows (see schema below)
    └── .sync-state.json              # cached sync-token for incremental runs
```

## Python API (for richer queries)

```python
from dingtalk_calendar import DingTalkCalendar

with DingTalkCalendar(user, pwd) as c:
    for cal in c.list_calendars():
        ics_map = c.fetch_events(cal, days_back=7, days_ahead=30)
        for ev in c.parse_events(ics_map):
            print(ev["dtstart"], ev["summary"])
```

### Event JSON schema

Each entry from `parse_events()` / `events.json`:

```json
{
  "uid": "...",
  "summary": "I·KUPAS CAMP LITE SOP",
  "description": "...",
  "location": "线上",
  "organizer": "mailto:...",
  "dtstart": "2026-05-21T02:00:00+00:00",    // ISO string for timed events
  "dtend":   "2026-05-21T03:00:00+00:00",    // OR date string (YYYY-MM-DD) for all-day
  "all_day": false,                           // true → dtstart/dtend are dates
  "rrule":   {"FREQ": ["WEEKLY"], "BYDAY": ["SU"]},  // null if non-recurring
  "status": "CONFIRMED",
  "attendees": [{"address": "mailto:...", "cn": "张三"}],
  "_href": "/dav/u_xxxxx/<cal>/<uid>.ics"
}
```

## Common pitfalls

- **401 Unauthorized** → user is using their login password instead of the app-specific CalDAV password. Tell them to generate one in 钉钉 settings.
- **PROPFIND auto-discovery fails** → DingTalk may not respond on `/.well-known/caldav`. Set `DINGTALK_PRINCIPAL` env var explicitly.
- **Chinese characters mojibake in console** → on Windows cmd, run with `PYTHONIOENCODING=utf-8 python -X utf8`. The JSON files themselves are always valid UTF-8.
- **Incremental sync returns nothing** → DingTalk's sync-token may have expired. Run `dingtalk-calendar sync --full` to reset.

## What this skill is NOT for

- Creating, modifying, or deleting events on the server (read-only).
- Other DingTalk APIs (chat, contacts, attendance) — only the CalDAV calendar surface.
