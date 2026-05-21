# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] — 2026-05-21

### Added
- `DingTalkCalendar` Python client class with PROPFIND auto-discovery,
  `list_calendars()`, `fetch_events()`, `sync_changes()`, `multiget()`,
  and static `parse_events()` helper.
- `caldav_sync.py` CLI wrapper:
  - `discover` — list every calendar collection under the principal.
  - `sync` — full / incremental export to ICS + JSON, sync-token cached.
- Structured event schema with `all_day` boolean and `rrule` as a dict
  (e.g. `{"FREQ": ["WEEKLY"], "BYDAY": ["SU"]}`).
- Claude Code skill manifest at `.claude/skills/dingtalk-calendar/SKILL.md`.
- `dingtalk-calendar` console-script entry point installed by pip.
- MIT license.
