"""
KTMB KITS (online.ktmb.com.my) 只读余票查询客户端
仅使用 Python 标准库 + requests，无需额外安装第三方 HTML 解析器。
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

import requests

KITS_BASE_URL = "https://online.ktmb.com.my"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

MONTHS_SHORT = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

# 常见站点别名 -> KITS 内部站点 ID
STATION_ALIASES: Dict[str, str] = {
    "SEREMBAN": "22700",
    "SBN": "22700",
    "KEMPAS BARU": "36900",
    "KMP": "36900",
    "JB SENTRAL": "37500",
    "JBS": "37500",
    "KL SENTRAL": "19100",
    "KUL": "19100",
    "GEMAS": "27800",
    "GMS": "27800",
    "SEGAMAT": "29100",
    "KLUANG": "33200",
    "KULAI": "36000",
    "KAJANG": "20400",
    "BANDAR TASEK SELATAN": "19600",
    "TBS": "19600",
    "PULAU SEBANG": "25100",
    "TAMPIN": "25100",
    "IPOH": "9000",
    "BUTTERWORTH": "100",
    "PADANG BESAR": "47300",
}


@dataclass
class KitsStation:
    id: str
    description: str
    station_data: str
    state: str = ""
    services: List[str] = field(default_factory=list)


@dataclass
class TrainOption:
    train_no: str
    service: str
    departure: str          # "HH:MM"
    arrival: str            # "HH:MM"
    duration_text: str
    seats_available: int    # 列表余票（若配置了 Cookie 且成功查到座位图，则更新为不含 OKU 的实际可买座位数）
    fare_text: str
    trip_data: str = ""
    excludes_oku: bool = False
    oku_seats: int = 0
    class_breakdown: str = ""


class KitsQueryError(Exception):
    """查询 KTMB 接口时出现的可预期异常"""


class _TripTableParser(HTMLParser):
    """解析 /Trip/Trip 返回的 HTML 表格行"""

    def __init__(self) -> None:
        super().__init__()
        self.rows: List[Tuple[List[str], str]] = []
        self._in_tbody = False
        self._in_tr = False
        self._in_td = False
        self._current_tds: List[str] = []
        self._current_td_parts: List[str] = []
        self._current_tripdata: str = ""

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_dict = dict(attrs)
        if tag == "tbody":
            self._in_tbody = True
        elif tag == "tr" and self._in_tbody:
            self._in_tr = True
            self._current_tds = []
            self._current_tripdata = ""
        elif tag == "td" and self._in_tr:
            self._in_td = True
            self._current_td_parts = []
        elif tag == "a" and self._in_tr:
            for k, v in attrs:
                if k.lower() == "data-tripdata" and v:
                    self._current_tripdata = v

    def handle_endtag(self, tag: str) -> None:
        if tag == "tbody":
            self._in_tbody = False
        elif tag == "tr" and self._in_tr:
            self._in_tr = False
            if self._current_tds:
                self.rows.append((self._current_tds, self._current_tripdata))
        elif tag == "td" and self._in_td:
            self._in_td = False
            text = re.sub(r"\s+", " ", "".join(self._current_td_parts)).strip()
            self._current_tds.append(text)

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._current_td_parts.append(data)


def format_onward_date(iso_date: str) -> str:
    """将 '2027-02-10' 转为 KTMB 表单需要的 '10 Feb 2027'"""
    parts = iso_date.strip().split("-")
    if len(parts) != 3:
        raise ValueError(f"日期格式错误: {iso_date}，请使用 YYYY-MM-DD（如 2027-02-10）")
    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
    return f"{day} {MONTHS_SHORT[month - 1]} {year}"


def _extract_input_value(html: str, name_or_id: str) -> Optional[str]:
    """从 HTML 中提取 <input id="..."/name="..." value="...">"""
    patterns = [
        rf'id="{re.escape(name_or_id)}"[^>]*value="([^"]+)"',
        rf'value="([^"]+)"[^>]*id="{re.escape(name_or_id)}"',
        rf'name="{re.escape(name_or_id)}"[^>]*value="([^"]+)"',
        rf'value="([^"]+)"[^>]*name="{re.escape(name_or_id)}"',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            return unescape(m.group(1))
    return None


class KtmbClient:
    """单次查询会话客户端（每次查询创建新实例，避免 Token 串话）"""

    def __init__(self, cookie_header: str = "", timeout: int = 25) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": DEFAULT_UA})
        self.timeout = timeout
        self.has_auth_cookie = bool(cookie_header.strip())
        if self.has_auth_cookie:
            self._seed_cookies(cookie_header)

    def _seed_cookies(self, cookie_header: str) -> None:
        for pair in cookie_header.split(";"):
            pair = pair.strip()
            if "=" in pair:
                k, v = pair.split("=", 1)
                self.session.cookies.set(k.strip(), v.strip(), domain="online.ktmb.com.my")

    def _load_home(self) -> Tuple[str, List[KitsStation]]:
        resp = self.session.get(f"{KITS_BASE_URL}/", timeout=self.timeout)
        if resp.status_code != 200:
            raise KitsQueryError(f"访问 KTMB 首页返回 HTTP {resp.status_code}（可能处于维护或触发了风控拦截）")

        html = resp.text
        rvt = _extract_input_value(html, "__RequestVerificationToken")
        grouped_m = re.search(r"var\s+groupedStations\s*=\s*(\[[\s\S]*?\]);", html)
        js_m = re.search(r"var\s+jsStations\s*=\s*(\[[\s\S]*?\]);", html)

        if not rvt or not grouped_m or not js_m:
            if "cloudflare" in html.lower() or "turnstile" in html.lower() or "captcha" in html.lower():
                raise KitsQueryError("KTMB 首页返回了人机验证页面（Cloudflare/CAPTCHA），程序已暂停解析，请稍后再试。")
            raise KitsQueryError("无法从 KTMB 首页提取站点列表或防伪 Token，官网页面结构可能已更新。")

        try:
            grouped = json.loads(grouped_m.group(1))
            js_list = json.loads(js_m.group(1))
        except json.JSONDecodeError as exc:
            raise KitsQueryError(f"解析 KTMB 站点 JSON 失败: {exc}") from exc

        token_by_id = {str(item["Id"]): item["StationData"] for item in js_list if "Id" in item and "StationData" in item}
        stations: List[KitsStation] = []
        for grp in grouped:
            state = grp.get("State", "")
            for st in grp.get("Stations", []):
                sid = str(st.get("Id", ""))
                sdata = token_by_id.get(sid)
                if sdata:
                    stations.append(
                        KitsStation(
                            id=sid,
                            description=str(st.get("Description", "")),
                            station_data=sdata,
                            state=state,
                            services=list(st.get("TrainServices", [])),
                        )
                    )
        return rvt, stations

    @staticmethod
    def resolve_station(stations: List[KitsStation], query: str) -> KitsStation:
        q = query.strip().upper()
        target_id = STATION_ALIASES.get(q)
        if target_id:
            for st in stations:
                if st.id == target_id:
                    return st

        # 精确匹配 ID 或名称
        for st in stations:
            if st.id.upper() == q or st.description.strip().upper() == q:
                return st

        # 模糊包含匹配
        matches = [st for st in stations if q in st.description.upper()]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = ", ".join(f"{m.description}({m.id})" for m in matches[:6])
            raise KitsQueryError(f"站点 '{query}' 匹配到多个候选: {names}，请填写更精确的名称。")

        raise KitsQueryError(f"在 KTMB 站点目录中找不到站点: '{query}'")

    def get_stations(self) -> List[KitsStation]:
        _, stations = self._load_home()
        return stations

    def search_trips(self, origin: str, destination: str, date_iso: str, pax: int = 1) -> List[TrainOption]:
        home_rvt, stations = self._load_home()
        from_st = self.resolve_station(stations, origin)
        to_st = self.resolve_station(stations, destination)

        # Step 1: POST /Trip 获取 SearchData 与 FormValidationCode
        trip_form_resp = self.session.post(
            f"{KITS_BASE_URL}/Trip",
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-User": "?1",
                "Upgrade-Insecure-Requests": "1",
                "Referer": f"{KITS_BASE_URL}/",
            },
            data={
                "FromStationData": from_st.station_data,
                "ToStationData": to_st.station_data,
                "FromStationId": from_st.id,
                "ToStationId": to_st.id,
                "OnwardDate": format_onward_date(date_iso),
                "ReturnDate": "",
                "PassengerCount": str(pax),
                "__RequestVerificationToken": home_rvt,
            },
            timeout=self.timeout,
        )
        if trip_form_resp.status_code != 200:
            raise KitsQueryError(f"提交查询表单 /Trip 返回 HTTP {trip_form_resp.status_code}")

        form_html = trip_form_resp.text
        search_data = _extract_input_value(form_html, "SearchData")
        form_val_code = _extract_input_value(form_html, "FormValidationCode")
        trip_rvt = _extract_input_value(form_html, "__RequestVerificationToken")

        if not search_data or not form_val_code or not trip_rvt:
            raise KitsQueryError("无法从 /Trip 响应中提取 SearchData 或 FormValidationCode（该日期可能尚未开放查询或页面结构变更）")

        # Step 2: POST /Trip/GetTripToken 置换旋转 Token
        ts_ms = int(time.time() * 1000)
        token_resp = self.session.post(
            f"{KITS_BASE_URL}/Trip/GetTripToken?t={ts_ms}",
            headers={
                "Content-Type": "application/json",
                "RequestVerificationToken": trip_rvt,
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{KITS_BASE_URL}/Trip",
            },
            json={"FormToken": form_val_code},
            timeout=self.timeout,
        )
        if token_resp.status_code != 200:
            raise KitsQueryError(f"/Trip/GetTripToken 返回 HTTP {token_resp.status_code}")

        try:
            rotated_token = token_resp.json().get("formToken")
        except ValueError as exc:
            raise KitsQueryError("解析 GetTripToken JSON 失败") from exc

        if not rotated_token:
            raise KitsQueryError("GetTripToken 未返回有效的 formToken")

        # Step 3: POST /Trip/Trip 获取车次列表
        listing_resp = self.session.post(
            f"{KITS_BASE_URL}/Trip/Trip",
            headers={
                "Content-Type": "application/json",
                "RequestVerificationToken": trip_rvt,
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{KITS_BASE_URL}/Trip",
            },
            json={
                "SearchData": search_data,
                "FormValidationCode": rotated_token,
                "DepartDate": date_iso,
                "IsReturn": False,
                "BookingTripSequenceNo": 1,
            },
            timeout=self.timeout,
        )
        if listing_resp.status_code != 200:
            raise KitsQueryError(f"/Trip/Trip 返回 HTTP {listing_resp.status_code}")

        try:
            envelope = listing_resp.json()
        except ValueError as exc:
            raise KitsQueryError("/Trip/Trip 返回内容不是有效 JSON") from exc

        if not envelope.get("status"):
            msg_code = envelope.get("messageCode")
            msgs = envelope.get("messages") or []
            raise KitsQueryError(f"KTMB 暂未返回该日期的车次数据 (messageCode={msg_code}, messages={msgs})")

        trains = self._parse_listing_html(envelope.get("data") or "")

        # Step 4 (可选): 如果用户提供了登录 Cookie，对有票车次进一步查 LayoutV2 排除 OKU 座位
        if self.has_auth_cookie:
            for tr in trains:
                if tr.seats_available > 0 and tr.trip_data:
                    self._enrich_layout_seats(tr, search_data, home_rvt, pax)

        return trains

    @staticmethod
    def _parse_listing_html(html: str) -> List[TrainOption]:
        parser = _TripTableParser()
        parser.feed(html)
        results: List[TrainOption] = []

        for tds, trip_data in parser.rows:
            if len(tds) < 6:
                continue
            # 示例: "Platinum - 9124" 或 "Gold - 9321" 或 "Ekspres Selatan - 45"
            m = re.search(r"(.+?)\s*-\s*(\d{2,5})", tds[0])
            if not m:
                continue
            service = m.group(1).strip()
            train_no = m.group(2).strip()
            departure = tds[1].strip()
            arrival = tds[2].strip()
            duration_text = tds[3].strip()
            seats_digits = re.sub(r"[^\d]", "", tds[4])
            seats_available = int(seats_digits) if seats_digits else 0
            fare_text = tds[5].strip()

            results.append(
                TrainOption(
                    train_no=train_no,
                    service=service,
                    departure=departure,
                    arrival=arrival,
                    duration_text=duration_text,
                    seats_available=seats_available,
                    fare_text=fare_text,
                    trip_data=trip_data,
                )
            )
        return results

    def _enrich_layout_seats(self, train: TrainOption, search_data: str, home_rvt: str, pax: int) -> None:
        """使用登录态 Cookie 查询 /Trip/LayoutV2，剔除 OKU 残障专属座"""
        try:
            resp = self.session.post(
                f"{KITS_BASE_URL}/Trip/LayoutV2",
                headers={
                    "Content-Type": "application/json",
                    "RequestVerificationToken": home_rvt,
                    "X-Requested-With": "XMLHttpRequest",
                },
                json={
                    "SearchData": search_data,
                    "TripData": train.trip_data,
                    "Pax": pax,
                },
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return
            payload = resp.json()
            if not payload.get("Status") or not payload.get("Data"):
                return

            coaches = payload["Data"].get("Coaches") or []
            normal_by_class: Dict[str, int] = {}
            oku_count = 0

            for coach in coaches:
                for seat in coach.get("Seats") or []:
                    if str(seat.get("Status")) != "1":
                        continue
                    st_code = str(seat.get("SeatType") or "")
                    st_name = str(seat.get("SeatTypeName") or "")
                    if "OKU" in st_code.upper() or "OKU" in st_name.upper():
                        oku_count += 1
                        continue
                    svc_type = seat.get("ServiceType")
                    price = seat.get("Price")
                    if not svc_type or not price:
                        continue
                    normal_by_class[svc_type] = normal_by_class.get(svc_type, 0) + 1

            train.seats_available = sum(normal_by_class.values())
            train.oku_seats = oku_count
            train.excludes_oku = True
            if normal_by_class:
                train.class_breakdown = ", ".join(f"{k}: {v}张" for k, v in normal_by_class.items())
        except Exception:
            # 如果 Cookie 过期则静默回退到公开列表余票数，不中断主监控流程
            pass
