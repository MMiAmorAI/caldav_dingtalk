# caldav-dingtalk v0.1.0

**首个公开发布版本。** 通过 CalDAV 协议读取钉钉日历(`calendar.dingtalk.com`),
导出为 ICS / JSON,支持 sync-token 增量同步。

## ✨ 主要特性

- **`DingTalkCalendar` Python 客户端类**
  - PROPFIND 自动发现 principal + calendar-home(支持 `/.well-known/caldav` 回退)
  - `list_calendars()` / `fetch_events()` / `sync_changes()` / `multiget()`
  - `parse_events()` 静态方法把 ICS 展平成结构化 dict
  - 上下文管理器协议 (`with` 语句)

- **`dingtalk-calendar` CLI**(pip 安装后的 console-script 入口)
  - `discover` —— 枚举账号下所有日历 collection
  - `sync` —— 全量 / 增量同步,自动管理 sync-token 缓存
  - 输出: 每个日历分目录,单事件 ICS + 合并 ICS + 结构化 JSON

- **结构化事件 schema**
  - `all_day: bool` 字段区分全天事件与定时事件
  - `rrule: dict` 解析为 `{"FREQ": ["WEEKLY"], "BYDAY": ["SU"]}` 形式
  - `attendees: [{address, cn}]` 含中文显示名

- **Claude Code Skill 集成**
  - `.claude/skills/dingtalk-calendar/SKILL.md` 描述触发场景与调用方式
  - 仓库 clone 到 `~/.claude/skills/` 后,可通过 `/dingtalk-calendar` 在 Claude Code 中触发

## 📦 安装

```bash
pip install caldav-dingtalk           # 发布到 PyPI 后
pip install .                          # 从源码
pip install caldav_dingtalk-0.1.0-py3-none-any.whl  # 直接装本 release 的 wheel
```

## 🚀 快速开始

```bash
export DINGTALK_USER="<dingtalk email / phone>"
export DINGTALK_PASS="<钉钉日历专用密码>"
dingtalk-calendar discover
dingtalk-calendar sync
```

或作为库:

```python
from dingtalk_calendar import DingTalkCalendar

with DingTalkCalendar(user, pwd) as c:
    for cal in c.list_calendars():
        for ev in c.parse_events(c.fetch_events(cal)):
            print(ev["dtstart"], ev["summary"])
```

## 📋 已知限制

- **只读** —— 不支持创建/修改/删除事件。
- **仅 DingTalk 验证过** —— 协议层是标准 CalDAV,理论上可对接其他服务器,但只在钉钉测试过认证流程。
- **凭据** —— 钉钉需要"日历专用密码"(在 钉钉客户端 → 日历设置 → 第三方接入 中生成),登录密码会被拒。

## 🔮 后续路线图

- 写操作支持(PUT / DELETE 事件)
- 多人 / 共享日历的权限处理
- PyPI 自动发布(GitHub Actions)
- 中文 / 英文双语 README 拆分

## 🙏 鸣谢

- [`requests`](https://docs.python-requests.org/) HTTP 层
- [`icalendar`](https://icalendar.readthedocs.io/) ICS 解析
- [`responses`](https://github.com/getsentry/responses) 测试 mock

## 📜 License

[MIT](LICENSE)
