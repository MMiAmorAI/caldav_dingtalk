# caldav-dingtalk

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)

通过 CalDAV 协议从钉钉日历服务器 (`calendar.dingtalk.com`) 拉取日历与事件,
导出为 ICS / JSON,支持 sync-token 增量同步。提供 Python 客户端类 +
CLI + Claude Code skill 三种使用方式。

## 安装

```bash
# 从源码安装(可编辑)
pip install -e .

# 或从 PyPI(发布后)
pip install caldav-dingtalk
```

安装后会暴露 `dingtalk-calendar` 命令。

## 配置凭据

通过环境变量传入,脚本不会读写明文密码:

```bash
export DINGTALK_USER="noreply_lijunjie@kupasai.com"
export DINGTALK_PASS="<钉钉日历专用密码 / app password>"
# 可选: 跳过自动发现,直接指定 principal
export DINGTALK_PRINCIPAL="/dav/users/u_7vjkrvc9"
# 可选: 自定义 base url
export DINGTALK_BASE="https://calendar.dingtalk.com"
```

> **注:** 钉钉的 CalDAV 通常需要"应用专用密码",
> 在钉钉客户端 → 日历设置 → 第三方接入 中生成,
> 不能直接用钉钉登录密码。

## CLI 用法

```bash
# 列出所有日历(写入 output/calendars.json)
dingtalk-calendar discover

# 首次运行 -> 全量(默认窗口: 过去 30 天 + 未来 365 天)
dingtalk-calendar sync

# 后续运行 -> 自动用上次保存的 sync-token 拉增量
dingtalk-calendar sync

# 强制重新全量
dingtalk-calendar sync --full --days-back 90 --days-ahead 730
```

未安装时也可以直接 `python caldav_sync.py ...`。

## Python 库用法

```python
from dingtalk_calendar import DingTalkCalendar

with DingTalkCalendar(user, pwd) as c:
    for cal in c.list_calendars():
        print(cal.displayname, cal.href)
        ics_map = c.fetch_events(cal, days_back=7, days_ahead=30)
        for ev in c.parse_events(ics_map):
            print(" ", ev["dtstart"], ev["summary"])

# 增量同步
changed, removed, new_token = c.sync_changes(cal, sync_token=old_token)
```

完整 API: `connect()` · `close()` · `list_calendars()` · `fetch_events()` ·
`sync_changes()` · `multiget()` · `parse_events()`(静态方法)。

## Claude Code Skill

仓库自带 `.claude/skills/dingtalk-calendar/SKILL.md`。把仓库放到
`~/.claude/skills/` 下,或作为 Claude Code plugin clone,即可用
`/dingtalk-calendar` 触发,让 Claude 帮你"导出钉钉日历"、"查本周日程"等。
触发关键词:钉钉日历 / DingTalk calendar / 导出日程 / sync calendar / 我的会议 / CalDAV 钉钉。

## 输出结构

```
output/
├── calendars.json                   # discover 写入的元数据索引
└── <calendar-displayname>/
    ├── events/<uid>.ics             # 单事件 ICS
    ├── events.ics                   # 合并后的完整 VCALENDAR
    ├── events.json                  # 结构化事件列表
    └── .sync-state.json             # sync-token + 上次同步时间
```

### 事件 JSON schema

```json
{
  "uid": "...",
  "summary": "I·KUPAS CAMP LITE SOP",
  "description": "...",
  "location": "线上",
  "organizer": "mailto:...",
  "dtstart": "2026-05-21T02:00:00+00:00",
  "dtend":   "2026-05-21T03:00:00+00:00",
  "all_day": false,
  "rrule":   {"FREQ": ["WEEKLY"], "BYDAY": ["SU"]},
  "status":  "CONFIRMED",
  "attendees": [{"address": "mailto:...", "cn": "张三"}],
  "_href": "/dav/u_xxxxx/<cal>/<uid>.ics"
}
```

- 全天事件: `all_day=true`,`dtstart` / `dtend` 是 `YYYY-MM-DD` 字符串。
- 普通事件: `all_day=false`,`dtstart` / `dtend` 是 ISO 时间戳。
- 周期事件: `rrule` 是 dict;非周期为 `null`。

## 工作流程

1. `PROPFIND /dav/` (Depth 0) 拿 `current-user-principal`
2. `PROPFIND <principal>` (Depth 0) 拿 `calendar-home-set`
3. `PROPFIND <home>` (Depth 1) 枚举所有 calendar collection
4. 对每个 collection:
   - 首次: `REPORT calendar-query` 拉时间窗内 VEVENT
   - 后续: `REPORT sync-collection` 拿变更 href,
     再 `REPORT calendar-multiget` 批量取 `calendar-data`
5. 单事件落盘 + 重建合并 ICS + 重新生成 events.json

## 常见问题

- **401 / 403** —— 大概率是密码不对,或需要去钉钉日历设置里启用 CalDAV 接入。
- **PROPFIND 自动发现失败** —— 钉钉服务器可能不响应 `/.well-known/caldav`,
  直接 `export DINGTALK_PRINCIPAL=/dav/users/u_xxxxx` 跳过即可。
- **events.json 为空但 ICS 正常** —— `icalendar` 包未安装,`pip install icalendar`。
- **Windows 控制台中文乱码** —— `set PYTHONIOENCODING=utf-8 && python -X utf8 ...`,JSON 文件本身永远是 UTF-8。

## License

[MIT](LICENSE)
