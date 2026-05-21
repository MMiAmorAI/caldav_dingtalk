"""DingTalk CalDAV client class.

Example:
    from dingtalk_calendar import DingTalkCalendar

    client = DingTalkCalendar(
        username="noreply_lijunjie@kupasai.com",
        password="<app-password>",
    )
    client.connect()                  # discovers principal + calendar-home
    for cal in client.list_calendars():
        print(cal.displayname, cal.href)
        events = client.fetch_events(cal, days_back=30, days_ahead=365)
        for ev in client.parse_events(events):
            print(" ", ev["summary"], ev["dtstart"])
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Iterable
from xml.etree import ElementTree as ET

import requests
from requests.auth import HTTPBasicAuth

try:
    from icalendar import Calendar as _ICal
except ImportError:
    _ICal = None

_NS = {
    "d": "DAV:",
    "c": "urn:ietf:params:xml:ns:caldav",
    "cs": "http://calendarserver.org/ns/",
}


@dataclass
class CalendarInfo:
    href: str
    displayname: str
    description: str = ""
    components: list[str] = field(default_factory=list)
    ctag: str = ""
    sync_token: str = ""


class DingTalkCalendarError(RuntimeError):
    pass


class DingTalkCalendar:
    """钉钉 CalDAV 客户端。

    典型用法:
        c = DingTalkCalendar(user, pwd)
        c.connect()
        cals = c.list_calendars()
        ics_map = c.fetch_events(cals[0])
        events = c.parse_events(ics_map)
    """

    DEFAULT_BASE = "https://calendar.dingtalk.com"

    def __init__(
        self,
        username: str,
        password: str,
        base_url: str = DEFAULT_BASE,
        principal: str | None = None,
        timeout: int = 30,
    ) -> None:
        self.username = username
        self.password = password
        self.base_url = base_url.rstrip("/")
        self.principal = principal
        self.timeout = timeout

        self._session: requests.Session | None = None
        self._calendar_home: str | None = None

    # ---------- lifecycle ----------

    def __enter__(self) -> "DingTalkCalendar":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def connect(self) -> None:
        """建立 session、自动发现 principal 与 calendar-home。"""
        self._session = requests.Session()
        self._session.auth = HTTPBasicAuth(self.username, self.password)
        self._session.headers.update({
            "User-Agent": "DingTalkCalendar/1.0",
            "Accept": "application/xml, text/xml, text/calendar",
        })
        if not self.principal:
            self.principal = self._discover_principal()
        self._calendar_home = self._discover_calendar_home(self.principal)

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    # ---------- low-level HTTP ----------

    def _request(
        self,
        method: str,
        url_or_path: str,
        body: str | None = None,
        depth: str | None = None,
    ) -> requests.Response:
        if self._session is None:
            raise DingTalkCalendarError("not connected; call connect() first")
        url = url_or_path if url_or_path.startswith("http") else self.base_url + url_or_path
        headers = {"Content-Type": 'application/xml; charset="utf-8"'}
        if depth is not None:
            headers["Depth"] = depth
        resp = self._session.request(
            method, url,
            data=body.encode("utf-8") if body else None,
            headers=headers, timeout=self.timeout,
        )
        if resp.status_code >= 400:
            raise DingTalkCalendarError(
                f"{method} {url} -> {resp.status_code}\n{resp.text[:500]}"
            )
        return resp

    @staticmethod
    def _multistatus(xml_bytes: bytes) -> list[ET.Element]:
        return ET.fromstring(xml_bytes).findall("d:response", _NS)

    @staticmethod
    def _prop(resp_el: ET.Element, *path: str) -> ET.Element | None:
        cur: ET.Element | None = resp_el.find("d:propstat/d:prop", _NS)
        for step in path:
            if cur is None:
                return None
            cur = cur.find(step if ":" in step else f"d:{step}", _NS)
        return cur

    @classmethod
    def _text(cls, resp_el: ET.Element, *path: str) -> str | None:
        el = cls._prop(resp_el, *path)
        return el.text if el is not None else None

    # ---------- discovery ----------

    def _discover_principal(self) -> str:
        body = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:">
  <d:prop><d:current-user-principal/></d:prop>
</d:propfind>"""
        for path in ("/dav/", "/.well-known/caldav", "/"):
            try:
                r = self._request("PROPFIND", path, body=body, depth="0")
            except DingTalkCalendarError:
                continue
            for el in self._multistatus(r.content):
                cup = self._prop(el, "current-user-principal", "href")
                if cup is not None and cup.text:
                    return cup.text.strip()
        raise DingTalkCalendarError(
            "could not auto-discover principal; pass principal=... explicitly"
        )

    def _discover_calendar_home(self, principal_path: str) -> str:
        body = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop><c:calendar-home-set/></d:prop>
</d:propfind>"""
        r = self._request("PROPFIND", principal_path, body=body, depth="0")
        for el in self._multistatus(r.content):
            home = self._prop(el, "c:calendar-home-set", "d:href")
            if home is not None and home.text:
                return home.text.strip()
        raise DingTalkCalendarError("calendar-home-set not found on principal")

    @property
    def calendar_home(self) -> str:
        if not self._calendar_home:
            raise DingTalkCalendarError("not connected; call connect() first")
        return self._calendar_home

    # ---------- public API ----------

    def list_calendars(self) -> list[CalendarInfo]:
        """列出该账号下所有日历 collection。"""
        body = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"
            xmlns:cs="http://calendarserver.org/ns/">
  <d:prop>
    <d:resourcetype/>
    <d:displayname/>
    <d:sync-token/>
    <cs:getctag/>
    <c:calendar-description/>
    <c:supported-calendar-component-set/>
  </d:prop>
</d:propfind>"""
        r = self._request("PROPFIND", self.calendar_home, body=body, depth="1")
        out: list[CalendarInfo] = []
        for el in self._multistatus(r.content):
            rtype = self._prop(el, "resourcetype")
            if rtype is None or rtype.find("c:calendar", _NS) is None:
                continue
            href_el = el.find("d:href", _NS)
            if href_el is None or not href_el.text:
                continue
            comps_el = self._prop(el, "c:supported-calendar-component-set")
            comps = [c.attrib.get("name", "") for c in comps_el.findall("c:comp", _NS)] if comps_el is not None else []
            ctag = self._prop(el, "cs:getctag")
            stok = self._prop(el, "sync-token")
            out.append(CalendarInfo(
                href=href_el.text.strip(),
                displayname=self._text(el, "displayname") or "",
                description=self._text(el, "c:calendar-description") or "",
                components=comps,
                ctag=ctag.text.strip() if ctag is not None and ctag.text else "",
                sync_token=stok.text.strip() if stok is not None and stok.text else "",
            ))
        return out

    def fetch_events(
        self,
        calendar: CalendarInfo | str,
        days_back: int = 30,
        days_ahead: int = 365,
    ) -> dict[str, str]:
        """全量拉取 VEVENT,返回 {event_href: ics_text}。

        calendar 可以是 CalendarInfo 或 href 字符串。
        """
        href = calendar.href if isinstance(calendar, CalendarInfo) else calendar
        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=days_back)).strftime("%Y%m%dT%H%M%SZ")
        end = (now + timedelta(days=days_ahead)).strftime("%Y%m%dT%H%M%SZ")
        body = f"""<?xml version="1.0" encoding="utf-8"?>
<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop>
    <d:getetag/>
    <c:calendar-data/>
  </d:prop>
  <c:filter>
    <c:comp-filter name="VCALENDAR">
      <c:comp-filter name="VEVENT">
        <c:time-range start="{start}" end="{end}"/>
      </c:comp-filter>
    </c:comp-filter>
  </c:filter>
</c:calendar-query>"""
        r = self._request("REPORT", href, body=body, depth="1")
        out: dict[str, str] = {}
        for el in self._multistatus(r.content):
            h = el.find("d:href", _NS)
            cdata = self._prop(el, "c:calendar-data")
            if h is not None and h.text and cdata is not None and cdata.text:
                out[h.text.strip()] = cdata.text
        return out

    def sync_changes(
        self,
        calendar: CalendarInfo | str,
        sync_token: str,
    ) -> tuple[dict[str, str], list[str], str]:
        """增量同步,返回 (changed {href: ics}, removed [href], new_sync_token)。"""
        href = calendar.href if isinstance(calendar, CalendarInfo) else calendar
        body = f"""<?xml version="1.0" encoding="utf-8"?>
<d:sync-collection xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:sync-token>{sync_token}</d:sync-token>
  <d:sync-level>1</d:sync-level>
  <d:prop><d:getetag/></d:prop>
</d:sync-collection>"""
        r = self._request("REPORT", href, body=body, depth="1")
        root = ET.fromstring(r.content)

        new_tok_el = root.find("d:sync-token", _NS)
        new_token = (new_tok_el.text or sync_token).strip() if new_tok_el is not None else sync_token

        changed_hrefs: list[str] = []
        removed: list[str] = []
        for el in root.findall("d:response", _NS):
            h_el = el.find("d:href", _NS)
            if h_el is None or not h_el.text:
                continue
            h = h_el.text.strip()
            status = el.find("d:status", _NS)
            if status is not None and status.text and "404" in status.text:
                removed.append(h)
            else:
                changed_hrefs.append(h)

        changed = self.multiget(href, changed_hrefs) if changed_hrefs else {}
        return changed, removed, new_token

    def multiget(
        self,
        calendar: CalendarInfo | str,
        event_hrefs: Iterable[str],
    ) -> dict[str, str]:
        """批量取指定 href 列表的事件 ICS。"""
        cal_href = calendar.href if isinstance(calendar, CalendarInfo) else calendar
        hrefs = list(event_hrefs)
        if not hrefs:
            return {}
        href_xml = "\n".join(f"  <d:href>{h}</d:href>" for h in hrefs)
        body = f"""<?xml version="1.0" encoding="utf-8"?>
<c:calendar-multiget xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop>
    <d:getetag/>
    <c:calendar-data/>
  </d:prop>
{href_xml}
</c:calendar-multiget>"""
        r = self._request("REPORT", cal_href, body=body, depth="1")
        out: dict[str, str] = {}
        for el in self._multistatus(r.content):
            h = el.find("d:href", _NS)
            cdata = self._prop(el, "c:calendar-data")
            if h is not None and h.text and cdata is not None and cdata.text:
                out[h.text.strip()] = cdata.text
        return out

    # ---------- parsing helpers ----------

    @staticmethod
    def parse_events(ics_map: dict[str, str]) -> list[dict]:
        """把 {href: ics} 展平为结构化事件 dict 列表。需要 icalendar 包。"""
        if _ICal is None:
            raise DingTalkCalendarError("icalendar not installed; pip install icalendar")
        rows: list[dict] = []
        for href, ics in ics_map.items():
            try:
                cal = _ICal.from_ical(ics)
            except Exception:
                continue
            for ev in cal.walk("VEVENT"):
                rows.append(DingTalkCalendar._vevent_to_dict(ev, href))
        return rows

    @staticmethod
    def _vevent_to_dict(ev, href: str = "") -> dict:
        def _dt(key):
            v = ev.get(key)
            if v is None:
                return None
            dt = getattr(v, "dt", v)
            if isinstance(dt, (date, datetime)):
                return dt.isoformat()
            return str(dt)

        def _is_all_day(key: str) -> bool:
            v = ev.get(key)
            if v is None:
                return False
            dt = getattr(v, "dt", v)
            return isinstance(dt, date) and not isinstance(dt, datetime)

        def _rrule_dict(rr):
            if rr is None:
                return None
            try:
                items = dict(rr).items()
            except Exception:
                return str(rr)
            out: dict = {}
            for k, val in items:
                if isinstance(val, list):
                    out[k] = [v.isoformat() if isinstance(v, (date, datetime)) else str(v)
                              for v in val]
                else:
                    out[k] = val.isoformat() if isinstance(val, (date, datetime)) else str(val)
            return out

        attendees = []
        raw = ev.get("attendee")
        if raw is not None:
            items = raw if isinstance(raw, list) else [raw]
            for a in items:
                cn = a.params.get("CN") if hasattr(a, "params") else None
                attendees.append({"address": str(a), "cn": cn})

        return {
            "uid": str(ev.get("uid", "")),
            "summary": str(ev.get("summary", "")),
            "description": str(ev.get("description", "")),
            "location": str(ev.get("location", "")),
            "organizer": str(ev.get("organizer", "")),
            "dtstart": _dt("dtstart"),
            "dtend": _dt("dtend"),
            "all_day": _is_all_day("dtstart"),
            "created": _dt("created"),
            "last_modified": _dt("last-modified"),
            "status": str(ev.get("status", "")),
            "rrule": _rrule_dict(ev.get("rrule")),
            "attendees": attendees,
            "_href": href,
        }






