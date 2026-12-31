"""
KTMB ETS 多用户双语共享版余票待机监控与 Telegram 控制面板 (@ETSticket_bot / Shiori)

特性：
1. 中英双语自由切换 (华语版 & English)：每位用户独立保存语言偏好，新朋友首次进入可一键选语言，也可随时点按钮或发 /lang 切换。
2. 多用户独立空间：你和朋友们的监控任务、暂停状态、语言、余票推送完全独立隔离。
3. 智能请求合并（Deduplication）：多人监控同路线同日期时，每轮只查一次 KTMB 官网，防封 IP。
4. 管理员专属控制面板（仅主人可见）：开放模式 / 邀请口令模式一键切换、用户管理。
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import threading
import time
try:
    import winsound  # 仅 Windows 本机响铃；云端 Linux 自动跳过
except ImportError:  # pragma: no cover
    winsound = None  # type: ignore[assignment]
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

import state_sync
from i18n import SUPPORTED_LANGS, tr_text
from ktmb_client import KITS_BASE_URL, KitsQueryError, KitsStation, KtmbClient, TrainOption

BASE_DIR = Path(__file__).resolve().parent
BUILD_TAG = "2026-12-31-admin-view-tasks"
ENV_PATH = BASE_DIR / ".env"
WATCHLIST_PATH = BASE_DIR / "watchlist.json"


# ==========================================
# 多用户数据结构与持久化存储 (watchlist.json)
# ==========================================

@dataclass
class UserProfile:
    chat_id: str
    name: str = "用户"
    username: str = ""
    lang: str = "zh"          # "zh" (华语版) | "en" (English)
    lang_chosen: bool = True
    paused: bool = False
    approved: bool = True
    blocked: bool = False
    joined_at: str = ""

    def display_label(self) -> str:
        uname = f" (@{self.username})" if self.username else ""
        return f"{self.name}{uname}"


@dataclass
class WatchTask:
    id: int
    owner_chat_id: str
    origin: str
    destination: str
    depart_date: str         # YYYY-MM-DD
    min_depart_time: str = "00:00"
    max_depart_time: str = "18:00"
    min_seats: int = 1
    enabled: bool = True
    known_trains: List[str] = field(default_factory=list)   # 已记录的预设时段内车次号基线，用于检测官方新增班次/加班车
    baseline_initialized: bool = False                      # 是否已完成首次车次基线扫描
    transfer_suggested: bool = False                        # 当直达为0趟时，是否已推送过智能转车拆分建议
    last_notified_sig: str = ""
    last_notified_ts: float = 0.0

    def time_window_str(self, lang: str = "zh") -> str:
        if self.min_depart_time in ("00:00", "0:00") and self.max_depart_time in ("23:59", "24:00"):
            return tr_text(lang, "tw_fmt_all")
        if self.min_depart_time in ("00:00", "0:00"):
            return tr_text(lang, "tw_fmt_before", max_t=self.max_depart_time)
        return f"{self.min_depart_time} ~ {self.max_depart_time}"


class WatchlistStore:
    """线程安全的多用户 & 多任务 & 语言偏好持久化管理器"""

    def __init__(self, path: Path, default_env: Dict[str, str]) -> None:
        self.path = path
        self.lock = threading.Lock()
        self.admin_chat_id: str = default_env.get("TELEGRAM_CHAT_ID", "").strip()
        self.access_mode: str = default_env.get("FRIEND_ACCESS_MODE", "open").strip().lower() or "open"
        self.invite_code: str = default_env.get("FRIEND_INVITE_CODE", "ets888").strip() or "ets888"
        self.max_tasks_per_user: int = int(default_env.get("MAX_TASKS_PER_USER", "6").strip() or "6")
        self.users: Dict[str, UserProfile] = {}
        self.tasks: List[WatchTask] = []
        self._load_or_init(default_env)

    def _load_or_init(self, env: Dict[str, str]) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if "access_mode" in raw:
                    self.access_mode = str(raw.get("access_mode", self.access_mode))
                if "invite_code" in raw:
                    self.invite_code = str(raw.get("invite_code", self.invite_code))

                raw_users = raw.get("users", {})
                if isinstance(raw_users, dict):
                    for cid, u in raw_users.items():
                        self.users[str(cid)] = UserProfile(
                            chat_id=str(cid),
                            name=str(u.get("name", "用户")),
                            username=str(u.get("username", "")),
                            lang=str(u.get("lang", "zh")) if u.get("lang") in SUPPORTED_LANGS else "zh",
                            lang_chosen=bool(u.get("lang_chosen", True)),
                            paused=bool(u.get("paused", False)),
                            approved=bool(u.get("approved", True)),
                            blocked=bool(u.get("blocked", False)),
                            joined_at=str(u.get("joined_at", "")),
                        )

                legacy_global_paused = bool(raw.get("global_paused", False))
                if self.admin_chat_id and self.admin_chat_id not in self.users:
                    self.users[self.admin_chat_id] = UserProfile(
                        chat_id=self.admin_chat_id,
                        name="管理员 (Owner)",
                        lang="zh",
                        lang_chosen=True,
                        paused=legacy_global_paused,
                        approved=True,
                        blocked=False,
                        joined_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    )

                fallback_owner = self.admin_chat_id or "local_owner"
                self.tasks = [
                    WatchTask(
                        id=int(t["id"]),
                        owner_chat_id=str(t.get("owner_chat_id") or fallback_owner),
                        origin=str(t["origin"]),
                        destination=str(t["destination"]),
                        depart_date=str(t["depart_date"]),
                        min_depart_time=str(t.get("min_depart_time", "00:00")),
                        max_depart_time=str(t.get("max_depart_time", "18:00")),
                        min_seats=int(t.get("min_seats", 1)),
                        enabled=bool(t.get("enabled", True)),
                        known_trains=[str(x) for x in t.get("known_trains", [])],
                        baseline_initialized=bool(t.get("baseline_initialized", False)),
                        transfer_suggested=bool(t.get("transfer_suggested", False)),
                    )
                    for t in raw.get("tasks", [])
                ]
                self.save()
                return
            except Exception as exc:
                print(f"[警告] 读取 watchlist.json 失败，将重新初始化: {exc}")

        owner_id = self.admin_chat_id or "local_owner"
        if self.admin_chat_id:
            self.users[self.admin_chat_id] = UserProfile(
                chat_id=self.admin_chat_id,
                name="管理员 (Owner)",
                lang="zh",
                lang_chosen=True,
                approved=True,
                joined_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )

        origin = env.get("ORIGIN_STATION", "SEREMBAN").strip() or "SEREMBAN"
        dest = env.get("DESTINATION_STATION", "KEMPAS BARU").strip() or "KEMPAS BARU"
        date_str = env.get("DEPART_DATE", "2027-02-10").strip() or "2027-02-10"
        min_t = env.get("MIN_DEPART_TIME", "00:00").strip() or "00:00"
        max_t = env.get("MAX_DEPART_TIME", "18:00").strip() or "18:00"
        seats = int(env.get("MIN_SEATS", "1").strip() or "1")

        self.tasks = [
            WatchTask(
                id=1,
                owner_chat_id=owner_id,
                origin=origin,
                destination=dest,
                depart_date=date_str,
                min_depart_time=min_t,
                max_depart_time=max_t,
                min_seats=seats,
                enabled=True,
            )
        ]
        self.save()

    def save(self) -> None:
        with self.lock:
            payload = {
                "version": 3,
                "access_mode": self.access_mode,
                "invite_code": self.invite_code,
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "users": {
                    cid: {
                        "chat_id": u.chat_id,
                        "name": u.name,
                        "username": u.username,
                        "lang": u.lang,
                        "lang_chosen": u.lang_chosen,
                        "paused": u.paused,
                        "approved": u.approved,
                        "blocked": u.blocked,
                        "joined_at": u.joined_at,
                    }
                    for cid, u in self.users.items()
                },
                "tasks": [
                    {
                        "id": t.id,
                        "owner_chat_id": t.owner_chat_id,
                        "origin": t.origin,
                        "destination": t.destination,
                        "depart_date": t.depart_date,
                        "min_depart_time": t.min_depart_time,
                        "max_depart_time": t.max_depart_time,
                        "min_seats": t.min_seats,
                        "enabled": t.enabled,
                        "known_trains": t.known_trains,
                        "baseline_initialized": t.baseline_initialized,
                        "transfer_suggested": t.transfer_suggested,
                    }
                    for t in self.tasks
                ],
            }
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            self.path.write_text(text, encoding="utf-8")
        state_sync.schedule_push("watchlist.json", text)

    def is_admin(self, chat_id: str) -> bool:
        return bool(self.admin_chat_id and chat_id == self.admin_chat_id)

    def get_lang(self, chat_id: str) -> str:
        u = self.users.get(chat_id)
        return u.lang if (u and u.lang in SUPPORTED_LANGS) else "zh"

    def set_lang(self, chat_id: str, lang: str) -> None:
        with self.lock:
            if chat_id in self.users:
                self.users[chat_id].lang = lang if lang in SUPPORTED_LANGS else "zh"
                self.users[chat_id].lang_chosen = True
        self.save()

    def ensure_user(self, chat_id: str, name: str, username: str, tg_lang_code: str = "") -> Tuple[UserProfile, bool]:
        is_new = False
        with self.lock:
            if not self.admin_chat_id:
                self.admin_chat_id = chat_id
                for t in self.tasks:
                    if t.owner_chat_id == "local_owner":
                        t.owner_chat_id = chat_id

            is_adm = (chat_id == self.admin_chat_id)
            if chat_id not in self.users:
                is_new = True
                approved_default = True if (is_adm or self.access_mode == "open") else False
                # 根据 Telegram 客户端语言智能预设初始语言，且标记 lang_chosen=False 以便首次弹出双语选择卡
                _code = tg_lang_code.lower()
                if _code.startswith("zh"):
                    init_lang = "zh"
                elif _code.startswith("ms"):
                    init_lang = "ms"
                elif _code.startswith("ja"):
                    init_lang = "ja"
                else:
                    init_lang = "en" if _code else "zh"
                self.users[chat_id] = UserProfile(
                    chat_id=chat_id,
                    name=name or "User",
                    username=username or "",
                    lang=init_lang,
                    lang_chosen=False,
                    paused=False,
                    approved=approved_default,
                    blocked=False,
                    joined_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
            else:
                u = self.users[chat_id]
                if name:
                    u.name = name
                if username:
                    u.username = username
                if is_adm:
                    u.approved = True
                    u.blocked = False
                elif self.access_mode == "open" and not u.blocked:
                    u.approved = True
            profile = self.users[chat_id]
        if is_new:
            self.save()
        return profile, is_new

    def list_user_tasks(self, chat_id: str) -> List[WatchTask]:
        with self.lock:
            return [t for t in self.tasks if t.owner_chat_id == chat_id]

    def list_all_active_tasks(self) -> List[WatchTask]:
        with self.lock:
            active_list: List[WatchTask] = []
            for t in self.tasks:
                if not t.enabled:
                    continue
                u = self.users.get(t.owner_chat_id)
                if u and (u.blocked or not u.approved or u.paused):
                    continue
                active_list.append(t)
            return active_list

    def add_task(
        self,
        owner_chat_id: str,
        origin: str,
        destination: str,
        depart_date: str,
        min_depart_time: str = "00:00",
        max_depart_time: str = "23:59",
        min_seats: int = 1,
        replace_user_tasks: bool = False,
    ) -> WatchTask:
        with self.lock:
            if replace_user_tasks:
                self.tasks = [t for t in self.tasks if t.owner_chat_id != owner_chat_id]
            next_id = max((t.id for t in self.tasks), default=0) + 1
            task = WatchTask(
                id=next_id,
                owner_chat_id=owner_chat_id,
                origin=origin.upper().strip(),
                destination=destination.upper().strip(),
                depart_date=depart_date.strip(),
                min_depart_time=min_depart_time.strip(),
                max_depart_time=max_depart_time.strip(),
                min_seats=max(1, min_seats),
                enabled=True,
            )
            self.tasks.append(task)
            if owner_chat_id in self.users:
                self.users[owner_chat_id].paused = False
        self.save()
        return task

    def remove_task(self, owner_chat_id: str, task_id: int, is_admin_override: bool = False) -> Optional[WatchTask]:
        removed = None
        with self.lock:
            for i, t in enumerate(self.tasks):
                if t.id == task_id and (t.owner_chat_id == owner_chat_id or is_admin_override):
                    removed = self.tasks.pop(i)
                    break
        if removed:
            self.save()
        return removed

    def get_task_by_id(self, owner_chat_id: str, task_id: int) -> Optional[WatchTask]:
        with self.lock:
            for t in self.tasks:
                if t.id == task_id and t.owner_chat_id == owner_chat_id:
                    return t
        return None

    def split_task_into_transfer(self, owner_chat_id: str, task_id: int, hub_station: str) -> Optional[Tuple[WatchTask, WatchTask]]:
        """将一个无直达任务一键拆分为 [Origin -> Hub] 和 [Hub -> Destination] 两个独立监控任务"""
        orig_task = self.get_task_by_id(owner_chat_id, task_id)
        if not orig_task:
            return None
        self.remove_task(owner_chat_id, task_id)
        t1 = self.add_task(
            owner_chat_id=owner_chat_id,
            origin=orig_task.origin,
            destination=hub_station,
            depart_date=orig_task.depart_date,
            min_depart_time=orig_task.min_depart_time,
            max_depart_time=orig_task.max_depart_time,
            min_seats=orig_task.min_seats,
        )
        t2 = self.add_task(
            owner_chat_id=owner_chat_id,
            origin=hub_station,
            destination=orig_task.destination,
            depart_date=orig_task.depart_date,
            min_depart_time=orig_task.min_depart_time,
            max_depart_time=orig_task.max_depart_time,
            min_seats=orig_task.min_seats,
        )
        return t1, t2

    def set_task_enabled(self, owner_chat_id: str, task_id: int, enabled: bool) -> Tuple[Optional[WatchTask], bool]:
        """设置任务启用/暂停。返回 (task, changed)。
        - 暂停时清空通知签名，之后恢复会立即按最新状态重新通报；
        - 对已经在监控中的任务点「继续监控」，只重置 30 分钟提醒冷却，不会立刻重复轰炸。"""
        target = None
        changed = False
        with self.lock:
            for t in self.tasks:
                if t.id == task_id and t.owner_chat_id == owner_chat_id:
                    changed = (t.enabled != enabled)
                    t.enabled = enabled
                    if changed and not enabled:
                        t.last_notified_sig = ""
                    elif not changed and enabled:
                        t.last_notified_ts = time.time()
                    target = t
                    break
        if target:
            self.save()
        return target, changed

    def toggle_task(self, owner_chat_id: str, task_id: int) -> Optional[WatchTask]:
        target = None
        with self.lock:
            for t in self.tasks:
                if t.id == task_id and t.owner_chat_id == owner_chat_id:
                    t.enabled = not t.enabled
                    t.last_notified_sig = ""
                    target = t
                    break
        if target:
            self.save()
        return target

    def set_user_paused(self, chat_id: str, paused: bool) -> None:
        with self.lock:
            if chat_id in self.users:
                self.users[chat_id].paused = paused
        self.save()

    def toggle_block_user(self, target_chat_id: str) -> Optional[UserProfile]:
        if target_chat_id == self.admin_chat_id:
            return None
        with self.lock:
            u = self.users.get(target_chat_id)
            if not u:
                return None
            u.blocked = not u.blocked
        self.save()
        return u


# ==========================================
# 工具函数：环境变量、日期/时间解析与校验
# ==========================================

def load_dotenv(path: Path) -> Dict[str, str]:
    cfg: Dict[str, str] = {}
    if not path.exists():
        return cfg
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        cfg[k] = v
        os.environ[k] = v
    return cfg


def update_env_value(path: Path, key: str, value: str) -> None:
    if not path.exists():
        path.write_text(f"{key}={value}\n", encoding="utf-8")
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    updated = False
    new_lines = []
    for line in lines:
        if re.match(rf"^\s*{re.escape(key)}\s*=", line):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}")
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def normalize_date_input(raw: str) -> Optional[str]:
    s = raw.strip()
    m1 = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", s)
    if m1:
        y, mo, d = int(m1.group(1)), int(m1.group(2)), int(m1.group(3))
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            return None
    m2 = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$", s)
    if m2:
        d, mo, y = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def parse_time_range_input(raw: str) -> Optional[Tuple[str, str]]:
    s = raw.strip().lower().replace("：", ":")
    if s in ("all", "any", "*", "all day", "anytime", "全天", "不限", "00:00-23:59",
             "semua", "sepanjang hari", "bila-bila masa", "終日", "全日", "いつでも"):
        return ("00:00", "23:59")

    def fmt_hm(h_str: str, m_str: str) -> Optional[str]:
        h, m = int(h_str), int(m_str)
        if h == 24 and m == 0:
            return "23:59"
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}"
        return None

    m_range = re.match(r"^(\d{1,2}):(\d{2})\s*(?:[-~至到]|to)\s*(\d{1,2}):(\d{2})$", s)
    if m_range:
        t1 = fmt_hm(m_range.group(1), m_range.group(2))
        t2 = fmt_hm(m_range.group(3), m_range.group(4))
        if t1 and t2 and t1 <= t2:
            return (t1, t2)
        return None

    m_before = re.match(r"^(?:<=?|-|before\s*)?\s*(\d{1,2}):(\d{2})\s*(?:前|之前|before)?$", s)
    if m_before:
        t2 = fmt_hm(m_before.group(1), m_before.group(2))
        if t2:
            return ("00:00", t2)

    m_after = re.match(r"^(?:>=?|after\s*)?\s*(\d{1,2}):(\d{2})\s*(?:-|后|之后|after)$", s)
    if m_after:
        t1 = fmt_hm(m_after.group(1), m_after.group(2))
        if t1:
            return (t1, "23:59")

    m_gt = re.match(r"^(?:>=?|after)\s*(\d{1,2}):(\d{2})$", s)
    if m_gt:
        t1 = fmt_hm(m_gt.group(1), m_gt.group(2))
        if t1:
            return (t1, "23:59")

    return None


def parse_hhmm_to_minutes(hhmm: str) -> Optional[int]:
    m = re.search(r"(\d{1,2}):(\d{2})", hhmm)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def play_local_alert_beep() -> None:
    try:
        for freq in (880, 1175, 1568):
            winsound.Beep(freq, 200)
    except Exception:
        pass


# ==========================================
# 核心查询与站点缓存
# ==========================================

class StationCatalogCache:
    def __init__(self) -> None:
        self._stations: List[KitsStation] = []
        self._loaded_at: float = 0.0
        self._lock = threading.Lock()

    def get_stations(self) -> List[KitsStation]:
        with self._lock:
            if self._stations and (time.time() - self._loaded_at < 21600):
                return self._stations
        client = KtmbClient()
        stations = client.get_stations()
        with self._lock:
            self._stations = stations
            self._loaded_at = time.time()
        return stations

    def validate_or_suggest(self, query: str) -> Tuple[Optional[KitsStation], List[KitsStation]]:
        stations = self.get_stations()
        try:
            st = KtmbClient.resolve_station(stations, query)
            return st, []
        except KitsQueryError:
            q = query.strip().upper()
            candidates = [
                s for s in stations
                if q in s.description.upper() or q in s.state.upper() or q == s.id
            ]
            return None, candidates[:10]


def fetch_route_trains(
    origin: str,
    destination: str,
    depart_date: str,
    pax: int,
    ktmb_cookie: str,
    assume_oku_baseline: bool,
) -> List[TrainOption]:
    client = KtmbClient(cookie_header=ktmb_cookie)
    all_trains = client.search_trips(origin=origin, destination=destination, date_iso=depart_date, pax=pax)

    if assume_oku_baseline and not ktmb_cookie:
        for tr in all_trains:
            if not tr.excludes_oku:
                svc_upper = tr.service.upper()
                oku_est = 4 if "PLATINUM" in svc_upper else (2 if "GOLD" in svc_upper else 0)
                if oku_est > 0:
                    tr.oku_seats = min(tr.seats_available, oku_est)
                    tr.seats_available = max(0, tr.seats_available - oku_est)
                    tr.excludes_oku = True
    return all_trains


def filter_trains_for_task(all_trains: List[TrainOption], task: WatchTask) -> Tuple[List[TrainOption], List[TrainOption]]:
    min_min = parse_hhmm_to_minutes(task.min_depart_time) or 0
    max_min = parse_hhmm_to_minutes(task.max_depart_time) or 1439
    in_window: List[TrainOption] = []
    available: List[TrainOption] = []
    for tr in all_trains:
        dep_min = parse_hhmm_to_minutes(tr.departure)
        if dep_min is not None and min_min <= dep_min <= max_min:
            in_window.append(tr)
            if tr.seats_available >= task.min_seats:
                available.append(tr)
    return in_window, available


# KTMB 全网四大核心换乘枢纽（按干线覆盖率优先级排序：西海岸南北总枢纽 KL Sentral -> 南北东交汇 Gemas -> 北马枢纽 Bukit Mertajam -> 东海岸 Gemas/Pasir Mas）
TRANSFER_HUB_CANDIDATES = [
    "KL SENTRAL",
    "GEMAS",
    "BUKIT MERTAJAM",
    "JB SENTRAL",
]


def detect_best_transfer_hub(origin: str, destination: str, depart_date: str) -> Optional[Tuple[str, int, int]]:
    """
    当 origin -> destination 直达车次为 0 时，自动探测最佳中转站。
    返回 (hub_name, leg1_train_count, leg2_train_count) 或 None。
    """
    orig_u = origin.strip().upper()
    dest_u = destination.strip().upper()

    for hub in TRANSFER_HUB_CANDIDATES:
        if hub == orig_u or hub == dest_u:
            continue
        try:
            c1 = KtmbClient()
            leg1 = c1.search_trips(origin=orig_u, destination=hub, date_iso=depart_date, pax=1)
            if not leg1:
                continue
            c2 = KtmbClient()
            leg2 = c2.search_trips(origin=hub, destination=dest_u, date_iso=depart_date, pax=1)
            if leg2:
                return (hub, len(leg1), len(leg2))
        except Exception:
            continue
    return None


# ==========================================
# Telegram 多用户双语交互控制器 (Shiori)
# ==========================================

POPULAR_STATIONS = [
    "KL SENTRAL", "JB SENTRAL", "KEMPAS BARU",
    "SEREMBAN", "GEMAS", "SEGAMAT",
    "KLUANG", "KULAI", "KAJANG",
    "IPOH", "BUTTERWORTH", "PADANG BESAR",
]


class TelegramBotController:
    def __init__(
        self,
        token: str,
        store: WatchlistStore,
        catalog: StationCatalogCache,
        ktmb_cookie: str,
        assume_oku_baseline: bool,
        wake_event: threading.Event,
    ) -> None:
        self.token = token
        self.store = store
        self.catalog = catalog
        self.ktmb_cookie = ktmb_cookie
        self.assume_oku_baseline = assume_oku_baseline
        self.wake_event = wake_event
        self.api_base = f"https://api.telegram.org/bot{self.token}"
        self.offset = 0
        self.bot_username = "ETSticket_bot"
        self.sessions: Dict[str, Dict[str, Any]] = {}

    def init_bot_meta(self) -> None:
        try:
            me = requests.get(f"{self.api_base}/getMe", timeout=10).json()
            if me.get("ok"):
                self.bot_username = me["result"].get("username", self.bot_username)
        except Exception:
            pass

        commands = [
            {"command": "menu", "description": "主菜单 / Main Menu"},
            {"command": "add", "description": "新增监控 / Add Route Watch"},
            {"command": "list", "description": "我的列表 / My Watchlist"},
            {"command": "check", "description": "立即查票 / Check Live Seats"},
            {"command": "lang", "description": "切换语言 / Language (中文/EN)"},
            {"command": "stations", "description": "搜索车站 / Search Stations"},
            {"command": "pause", "description": "暂停提醒 / Pause Alerts"},
            {"command": "resume", "description": "恢复提醒 / Resume Alerts"},
        ]
        try:
            requests.post(f"{self.api_base}/setMyCommands", json={"commands": commands}, timeout=10)
        except Exception:
            pass

    def send_message(
        self,
        text: str,
        chat_id: str,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not self.token or not chat_id:
            return False
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        try:
            resp = requests.post(f"{self.api_base}/sendMessage", json=payload, timeout=15)
            return bool(resp.json().get("ok"))
        except Exception as exc:
            print(f"[Telegram 发送失败 -> {chat_id}] {exc}")
            return False

    def answer_callback(self, callback_id: str, text: str = "") -> None:
        try:
            requests.post(
                f"{self.api_base}/answerCallbackQuery",
                json={"callback_query_id": callback_id, "text": text},
                timeout=10,
            )
        except Exception:
            pass

    @staticmethod
    def language_picker_keyboard() -> Dict[str, Any]:
        return {
            "inline_keyboard": [
                [
                    {"text": "🇨🇳 华语版 (中文)", "callback_data": "setlang:zh"},
                    {"text": "🇬🇧 English", "callback_data": "setlang:en"},
                ],
                [
                    {"text": "🇲🇾 Bahasa Malaysia", "callback_data": "setlang:ms"},
                    {"text": "🇯🇵 日本語", "callback_data": "setlang:ja"},
                ],
            ]
        }

    def send_language_picker(self, chat_id: str) -> None:
        lang = self.store.get_lang(chat_id)
        self.send_message(
            tr_text(lang, "lang_prompt"),
            chat_id=chat_id,
            reply_markup=self.language_picker_keyboard(),
        )

    def main_menu_keyboard(self, chat_id: str) -> Dict[str, Any]:
        lang = self.store.get_lang(chat_id)
        rows = [
            [
                {"text": tr_text(lang, "btn_add"), "callback_data": "cmd:add"},
                {"text": tr_text(lang, "btn_replace"), "callback_data": "cmd:replace"},
            ],
            [
                {"text": tr_text(lang, "btn_list"), "callback_data": "cmd:list"},
                {"text": tr_text(lang, "btn_check"), "callback_data": "cmd:check"},
            ],
            [
                {"text": tr_text(lang, "btn_pause"), "callback_data": "cmd:pause"},
                {"text": tr_text(lang, "btn_resume"), "callback_data": "cmd:resume"},
            ],
            [
                {"text": tr_text(lang, "btn_lang_toggle"), "callback_data": "cmd:lang"},
            ],
        ]
        if self.store.is_admin(chat_id):
            rows.append([
                {"text": tr_text(lang, "btn_admin"), "callback_data": "cmd:admin"},
            ])
        return {"inline_keyboard": rows}

    def station_picker_keyboard(self, chat_id: str, prefix: str, exclude: str = "") -> Dict[str, Any]:
        lang = self.store.get_lang(chat_id)
        rows: List[List[Dict[str, str]]] = []
        row: List[Dict[str, str]] = []
        for st_name in POPULAR_STATIONS:
            if st_name.upper() == exclude.upper():
                continue
            row.append({"text": st_name.title(), "callback_data": f"{prefix}:{st_name}"})
            if len(row) == 3:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}])
        return {"inline_keyboard": rows}

    def time_window_keyboard(self, chat_id: str) -> Dict[str, Any]:
        lang = self.store.get_lang(chat_id)
        return {
            "inline_keyboard": [
                [
                    {"text": tr_text(lang, "tw_morning"), "callback_data": "tw:06:00-12:00"},
                    {"text": tr_text(lang, "tw_afternoon"), "callback_data": "tw:12:00-18:00"},
                ],
                [
                    {"text": tr_text(lang, "tw_before_eve"), "callback_data": "tw:00:00-18:00"},
                    {"text": tr_text(lang, "tw_night"), "callback_data": "tw:18:00-23:59"},
                ],
                [
                    {"text": tr_text(lang, "tw_all"), "callback_data": "tw:00:00-23:59"},
                ],
                [{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}],
            ]
        }

    def seats_keyboard(self, chat_id: str) -> Dict[str, Any]:
        lang = self.store.get_lang(chat_id)
        return {
            "inline_keyboard": [
                [
                    {"text": tr_text(lang, "seat_unit", n=1), "callback_data": "seats:1"},
                    {"text": tr_text(lang, "seat_unit", n=2), "callback_data": "seats:2"},
                    {"text": tr_text(lang, "seat_unit", n=3), "callback_data": "seats:3"},
                    {"text": tr_text(lang, "seat_unit", n=4), "callback_data": "seats:4"},
                ],
                [{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}],
            ]
        }

    def alert_keyboard(self, chat_id: str, task_id: int, include_ack: bool = True) -> Dict[str, Any]:
        """通报消息下方的操作按钮：OK/知道了(暂停监控) · 继续监控 · 删除任务。"""
        lang = self.store.get_lang(chat_id)
        rows: List[List[Dict[str, str]]] = []
        if include_ack:
            rows.append([{"text": tr_text(lang, "alert_btn_ack"), "callback_data": f"ack:{task_id}"}])
        rows.append([
            {"text": tr_text(lang, "alert_btn_continue"), "callback_data": f"resume_task:{task_id}"},
            {"text": tr_text(lang, "alert_btn_delete"), "callback_data": f"del_alert:{task_id}"},
        ])
        rows.append([{"text": tr_text(lang, "btn_back_menu"), "callback_data": "cmd:menu"}])
        return {"inline_keyboard": rows}

    def send_menu(self, chat_id: str) -> None:
        lang = self.store.get_lang(chat_id)
        user = self.store.users.get(chat_id)
        tasks = self.store.list_user_tasks(chat_id)
        active_cnt = sum(1 for t in tasks if t.enabled)
        is_paused = user.paused if user else False
        role_badge = " 👑" if self.store.is_admin(chat_id) else ""
        welcome_name = user.name if user else ("朋友" if lang == "zh" else "User")

        status_val = (
            tr_text(lang, "menu_status_paused")
            if is_paused
            else tr_text(lang, "menu_status_active", active=active_cnt, total=len(tasks))
        )

        lines = [
            tr_text(lang, "menu_title"),
            tr_text(lang, "menu_user", name=welcome_name, badge=role_badge),
            tr_text(lang, "menu_status_line", status=status_val),
            "",
            tr_text(lang, "menu_tasks_header"),
        ]
        if not tasks:
            lines.append(tr_text(lang, "menu_tasks_empty"))
        else:
            for t in tasks:
                icon = "✅" if t.enabled else "⏸"
                lines.append(
                    tr_text(
                        lang,
                        "menu_task_item",
                        icon=icon,
                        id=t.id,
                        orig=t.origin,
                        dest=t.destination,
                        date=t.depart_date,
                        tw=t.time_window_str(lang),
                        seats=t.min_seats,
                    )
                )

        lines.extend(["", tr_text(lang, "menu_tips")])
        self.send_message("\n".join(lines), chat_id=chat_id, reply_markup=self.main_menu_keyboard(chat_id))

    def send_admin_panel(self, chat_id: str) -> None:
        if not self.store.is_admin(chat_id):
            return
        lang = self.store.get_lang(chat_id)
        direct_link = f"https://t.me/{self.bot_username}"
        invite_link = (
            f"https://t.me/{self.bot_username}?start={self.store.invite_code}"
            if self.store.access_mode == "code"
            else direct_link
        )

        if lang != "zh":
            mode_desc = (
                "🔓 <b>Open Mode</b> (Friends can tap Start and use immediately)"
                if self.store.access_mode == "open"
                else f"🔐 <b>Invite Code Mode</b> (New users must send <code>/join {self.store.invite_code}</code>)"
            )
            lines = [
                "👑 <b>Admin Panel — Friends & Access Control</b>",
                "",
                f"Access Mode: {mode_desc}",
                f"🔑 Invite Code: <code>{self.store.invite_code}</code> (Change via <code>/setcode NEWCODE</code>)",
                "",
                "🔗 <b>Share Link for Friends:</b>",
                f"<code>{invite_link}</code>",
                "",
                f"👥 <b>Registered Users ({len(self.store.users)}):</b>",
            ]
            mode_toggle_txt = "🔐 Switch to Invite-Code Mode" if self.store.access_mode == "open" else "🔓 Switch to Open Mode"
        else:
            mode_desc = (
                "🔓 <b>开放模式</b>（朋友点开机器人 Start 就能直接用）"
                if self.store.access_mode == "open"
                else f"🔐 <b>口令模式</b>（新朋友需发送 <code>/join {self.store.invite_code}</code> 才能用）"
            )
            lines = [
                "👑 <b>管理员面板：朋友共享与权限控制</b>",
                "",
                f"当前准入模式：{mode_desc}",
                f"🔑 当前邀请口令：<code>{self.store.invite_code}</code>（可发 <code>/setcode 新口令</code> 修改）",
                "",
                "🔗 <b>发给朋友的快捷分享链接：</b>",
                f"<code>{invite_link}</code>",
                "",
                f"👥 <b>已加入用户列表（共 {len(self.store.users)} 人）：</b>",
            ]
            mode_toggle_txt = "🔐 切换为「需口令加入」" if self.store.access_mode == "open" else "🔓 切换为「所有人直接可用」"

        kb_rows: List[List[Dict[str, str]]] = [
            [{"text": "📋 View All User Tasks" if lang != "zh" else "📋 查看所有用户任务详情", "callback_data": "adm:tasks"}],
            [{"text": mode_toggle_txt, "callback_data": "adm:toggle_mode"}],
        ]

        for cid, u in self.store.users.items():
            u_tasks = self.store.list_user_tasks(cid)
            lang_tag = {"en": "EN", "ms": "BM", "ja": "JA"}.get(u.lang, "华语")
            adm_tag = (" [👑You]" if lang != "zh" else " [👑你自己]") if cid == self.store.admin_chat_id else ""
            st_tag = ("🚫Blocked" if u.blocked else "✅OK") if lang != "zh" else ("🚫已禁用" if u.blocked else "✅正常")
            lines.append(f"• <b>{u.display_label()}</b>{adm_tag} [{lang_tag}] — {st_tag} | Tasks: {len(u_tasks)}")
            if cid != self.store.admin_chat_id:
                btn_txt = (
                    (f"✅ Unblock {u.name}" if u.blocked else f"🚫 Block {u.name}")
                    if lang != "zh"
                    else (f"✅ 解封 {u.name}" if u.blocked else f"🚫 禁用 {u.name}")
                )
                kb_rows.append([{"text": btn_txt, "callback_data": f"adm:block:{cid}"}])

        kb_rows.append([{"text": tr_text(lang, "btn_back_menu"), "callback_data": "cmd:menu"}])
        self.send_message("\n".join(lines), chat_id=chat_id, reply_markup={"inline_keyboard": kb_rows})

    def send_admin_tasks(self, chat_id: str) -> None:
        """管理员只读查看所有用户的监控任务详情（出发/到达站、日期、时间段、票数、状态）。"""
        if not self.store.is_admin(chat_id):
            return
        lang = self.store.get_lang(chat_id)
        header = "📋 <b>All Users' Watch Tasks</b>" if lang != "zh" else "📋 <b>所有用户的监控任务详情</b>"
        lines = [header, ""]
        total_tasks = 0
        for cid, u in self.store.users.items():
            u_tasks = self.store.list_user_tasks(cid)
            total_tasks += len(u_tasks)
            u_state = (" ⏸[User Paused]" if lang != "zh" else " ⏸[用户已暂停]") if u.paused else ""
            lines.append(f"👤 <b>{u.display_label()}</b>{u_state}")
            if not u_tasks:
                lines.append("   <i>(No tasks)</i>" if lang != "zh" else "   <i>（暂无任务）</i>")
            else:
                for t in u_tasks:
                    icon = "✅" if t.enabled else "⏸"
                    lines.append(
                        f"   {icon} <b>#{t.id}</b> {t.origin} ➡️ {t.destination}\n"
                        f"       📅 <code>{t.depart_date}</code> | 🕒 {t.time_window_str(lang)} | 💺 ≥{t.min_seats}"
                    )
            lines.append("")
        lines.append(f"Total: {len(self.store.users)} users, {total_tasks} tasks" if lang != "zh" else f"总计：{len(self.store.users)} 位用户，{total_tasks} 个任务")
        kb = {
            "inline_keyboard": [
                [{"text": "👑 Back to Admin Panel" if lang != "zh" else "👑 返回管理员面板", "callback_data": "cmd:admin"}],
                [{"text": tr_text(lang, "btn_back_menu"), "callback_data": "cmd:menu"}],
            ]
        }
        self.send_message("\n".join(lines), chat_id=chat_id, reply_markup=kb)

    def send_task_list_manager(self, chat_id: str) -> None:
        lang = self.store.get_lang(chat_id)
        tasks = self.store.list_user_tasks(chat_id)
        if not tasks:
            self.send_message(
                tr_text(lang, "list_empty"),
                chat_id=chat_id,
                reply_markup={"inline_keyboard": [[{"text": tr_text(lang, "btn_add"), "callback_data": "cmd:add"}]]},
            )
            return

        lines = [tr_text(lang, "list_header"), ""]
        kb_rows: List[List[Dict[str, str]]] = []
        for t in tasks:
            state_txt = tr_text(lang, "list_state_on") if t.enabled else tr_text(lang, "list_state_off")
            toggle_btn_txt = tr_text(lang, "list_btn_pause", id=t.id) if t.enabled else tr_text(lang, "list_btn_resume", id=t.id)
            lines.append(
                tr_text(
                    lang,
                    "list_item_line",
                    id=t.id,
                    state=state_txt,
                    orig=t.origin,
                    dest=t.destination,
                    date=t.depart_date,
                    tw=t.time_window_str(lang),
                    seats=t.min_seats,
                )
            )
            kb_rows.append([
                {"text": toggle_btn_txt, "callback_data": f"toggle:{t.id}"},
                {"text": tr_text(lang, "list_btn_del", id=t.id), "callback_data": f"del:{t.id}"},
            ])

        kb_rows.append([
            {"text": tr_text(lang, "btn_add"), "callback_data": "cmd:add"},
            {"text": tr_text(lang, "btn_back_menu"), "callback_data": "cmd:menu"},
        ])
        self.send_message("\n".join(lines), chat_id=chat_id, reply_markup={"inline_keyboard": kb_rows})

    def start_add_wizard(self, chat_id: str, replace_all: bool = False) -> None:
        lang = self.store.get_lang(chat_id)
        user_tasks = self.store.list_user_tasks(chat_id)
        if not replace_all and not self.store.is_admin(chat_id) and len(user_tasks) >= self.store.max_tasks_per_user:
            self.send_message(tr_text(lang, "max_tasks_reached", max_n=self.store.max_tasks_per_user), chat_id=chat_id)
            return

        mode_title = tr_text(lang, "wiz_title_replace") if replace_all else tr_text(lang, "wiz_title_add")
        self.sessions[chat_id] = {
            "step": "origin",
            "draft": {"replace_all": replace_all},
        }
        self.send_message(
            f"{mode_title}\n\n{tr_text(lang, 'wiz_step1_body')}",
            chat_id=chat_id,
            reply_markup=self.station_picker_keyboard(chat_id, "pick_orig"),
        )

    def handle_wizard_origin(self, chat_id: str, raw_station: str) -> None:
        lang = self.store.get_lang(chat_id)
        st, suggestions = self.catalog.validate_or_suggest(raw_station)
        if not st:
            if suggestions:
                sug_btns = [[{"text": f"{s.description} ({s.state})", "callback_data": f"pick_orig:{s.description}"}] for s in suggestions[:6]]
                sug_btns.append([{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}])
                self.send_message(
                    tr_text(lang, "wiz_station_suggest", q=raw_station),
                    chat_id=chat_id,
                    reply_markup={"inline_keyboard": sug_btns},
                )
            else:
                self.send_message(tr_text(lang, "wiz_station_not_found", q=raw_station), chat_id=chat_id)
            return

        sess = self.sessions[chat_id]
        sess["draft"]["origin"] = st.description
        sess["step"] = "destination"
        self.send_message(
            tr_text(lang, "wiz_step2_body", orig=st.description),
            chat_id=chat_id,
            reply_markup=self.station_picker_keyboard(chat_id, "pick_dest", exclude=st.description),
        )

    def handle_wizard_destination(self, chat_id: str, raw_station: str) -> None:
        lang = self.store.get_lang(chat_id)
        st, suggestions = self.catalog.validate_or_suggest(raw_station)
        if not st:
            if suggestions:
                sug_btns = [[{"text": f"{s.description} ({s.state})", "callback_data": f"pick_dest:{s.description}"}] for s in suggestions[:6]]
                sug_btns.append([{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}])
                self.send_message(
                    tr_text(lang, "wiz_station_suggest", q=raw_station),
                    chat_id=chat_id,
                    reply_markup={"inline_keyboard": sug_btns},
                )
            else:
                self.send_message(tr_text(lang, "wiz_station_not_found", q=raw_station), chat_id=chat_id)
            return

        sess = self.sessions[chat_id]
        if st.description.upper() == sess["draft"]["origin"].upper():
            self.send_message(tr_text(lang, "wiz_same_station"), chat_id=chat_id)
            return

        sess["draft"]["destination"] = st.description
        sess["step"] = "date"
        self.send_message(
            tr_text(lang, "wiz_step3_body", orig=sess["draft"]["origin"], dest=st.description),
            chat_id=chat_id,
            reply_markup={"inline_keyboard": [[{"text": tr_text(lang, "btn_cancel"), "callback_data": "cmd:cancel"}]]},
        )

    def handle_wizard_date(self, chat_id: str, raw_date: str) -> None:
        lang = self.store.get_lang(chat_id)
        iso_date = normalize_date_input(raw_date)
        if not iso_date:
            self.send_message(tr_text(lang, "wiz_bad_date"), chat_id=chat_id)
            return

        sess = self.sessions[chat_id]
        sess["draft"]["depart_date"] = iso_date
        sess["step"] = "time_window"
        self.send_message(
            tr_text(lang, "wiz_step4_body", date=iso_date),
            chat_id=chat_id,
            reply_markup=self.time_window_keyboard(chat_id),
        )

    def handle_wizard_time(self, chat_id: str, raw_time: str) -> None:
        lang = self.store.get_lang(chat_id)
        parsed = parse_time_range_input(raw_time)
        if not parsed:
            self.send_message(tr_text(lang, "wiz_bad_time"), chat_id=chat_id)
            return

        sess = self.sessions[chat_id]
        sess["draft"]["min_depart_time"] = parsed[0]
        sess["draft"]["max_depart_time"] = parsed[1]
        sess["step"] = "seats"
        self.send_message(
            tr_text(lang, "wiz_step5_body", t1=parsed[0], t2=parsed[1]),
            chat_id=chat_id,
            reply_markup=self.seats_keyboard(chat_id),
        )

    def handle_wizard_seats(self, chat_id: str, raw_seats: str) -> None:
        lang = self.store.get_lang(chat_id)
        if not raw_seats.strip().isdigit() or int(raw_seats.strip()) < 1:
            self.send_message(tr_text(lang, "wiz_bad_seats"), chat_id=chat_id)
            return

        seats = int(raw_seats.strip())
        draft = self.sessions.pop(chat_id, {}).get("draft", {})
        task = self.store.add_task(
            owner_chat_id=chat_id,
            origin=draft["origin"],
            destination=draft["destination"],
            depart_date=draft["depart_date"],
            min_depart_time=draft["min_depart_time"],
            max_depart_time=draft["max_depart_time"],
            min_seats=seats,
            replace_user_tasks=bool(draft.get("replace_all", False)),
        )

        self.send_message(
            tr_text(
                lang,
                "wiz_saved",
                id=task.id,
                orig=task.origin,
                dest=task.destination,
                date=task.depart_date,
                tw=task.time_window_str(lang),
                seats=task.min_seats,
            ),
            chat_id=chat_id,
            reply_markup=self.main_menu_keyboard(chat_id),
        )
        self.wake_event.set()

    def handle_quick_command(self, chat_id: str, arg_str: str) -> None:
        lang = self.store.get_lang(chat_id)
        if not arg_str.strip():
            self.send_message(tr_text(lang, "quick_help"), chat_id=chat_id)
            return

        user_tasks = self.store.list_user_tasks(chat_id)
        if not self.store.is_admin(chat_id) and len(user_tasks) >= self.store.max_tasks_per_user:
            self.send_message(tr_text(lang, "max_tasks_reached", max_n=self.store.max_tasks_per_user), chat_id=chat_id)
            return

        parts = [p.strip() for p in arg_str.split("|")]
        if len(parts) < 2 or "->" not in parts[0]:
            self.send_message(tr_text(lang, "quick_bad"), chat_id=chat_id)
            return

        orig_raw, dest_raw = [x.strip() for x in parts[0].split("->", 1)]
        date_iso = normalize_date_input(parts[1])
        time_pair = parse_time_range_input(parts[2]) if len(parts) >= 3 else ("00:00", "23:59")
        seats = int(parts[3]) if (len(parts) >= 4 and parts[3].isdigit()) else 1

        st_orig, _ = self.catalog.validate_or_suggest(orig_raw)
        st_dest, _ = self.catalog.validate_or_suggest(dest_raw)
        if not st_orig or not st_dest or not date_iso or not time_pair:
            self.send_message(tr_text(lang, "quick_bad"), chat_id=chat_id)
            return

        task = self.store.add_task(
            owner_chat_id=chat_id,
            origin=st_orig.description,
            destination=st_dest.description,
            depart_date=date_iso,
            min_depart_time=time_pair[0],
            max_depart_time=time_pair[1],
            min_seats=seats,
        )
        self.send_message(
            tr_text(
                lang,
                "quick_ok",
                id=task.id,
                orig=task.origin,
                dest=task.destination,
                date=task.depart_date,
                tw=task.time_window_str(lang),
                seats=task.min_seats,
            ),
            chat_id=chat_id,
            reply_markup=self.main_menu_keyboard(chat_id),
        )
        self.wake_event.set()

    def handle_immediate_check(self, chat_id: str) -> None:
        lang = self.store.get_lang(chat_id)
        tasks = [t for t in self.store.list_user_tasks(chat_id) if t.enabled]
        if not tasks:
            self.send_message(tr_text(lang, "check_no_tasks"), chat_id=chat_id)
            return

        self.send_message(tr_text(lang, "check_running", n=len(tasks)), chat_id=chat_id)
        for t in tasks:
            try:
                all_trains = fetch_route_trains(
                    t.origin, t.destination, t.depart_date, t.min_seats, self.ktmb_cookie, self.assume_oku_baseline
                )
                in_win, avail = filter_trains_for_task(all_trains, t)
                min_m = parse_hhmm_to_minutes(t.min_depart_time) or 0
                max_m = parse_hhmm_to_minutes(t.max_depart_time) or 1439

                lines = [
                    tr_text(
                        lang,
                        "check_card_header",
                        id=t.id,
                        orig=t.origin,
                        dest=t.destination,
                        date=t.depart_date,
                        tw=t.time_window_str(lang),
                    )
                ]
                if not all_trains:
                    lines.append(tr_text(lang, "check_no_trains"))
                    self.send_message("\n".join(lines), chat_id=chat_id)
                    # 手动点 /check 查出 0 趟直达时，也自动探测并弹出中转一键拆分按钮
                    self.maybe_send_transfer_suggestion(t, force=True)
                else:
                    for tr in all_trains:
                        dm = parse_hhmm_to_minutes(tr.departure)
                        in_target = dm is not None and (min_m <= dm <= max_m)
                        flag = "🎯" if (in_target and tr.seats_available >= t.min_seats) else ("🔹" if in_target else "⚪️")
                        oku_note = tr_text(lang, "check_oku_tag") if tr.excludes_oku else ""
                        lines.append(
                            tr_text(
                                lang,
                                "check_row",
                                flag=flag,
                                dep=tr.departure,
                                arr=tr.arrival[:5],
                                svc=tr.service,
                                no=tr.train_no,
                                seats=tr.seats_available,
                                oku=oku_note,
                                fare=tr.fare_text,
                            )
                        )
                    lines.append("")
                    if avail:
                        lines.append(tr_text(lang, "check_summary_found", in_win=len(in_win), avail=len(avail), url=KITS_BASE_URL))
                    else:
                        lines.append(tr_text(lang, "check_summary_zero", in_win=len(in_win)))
                    self.send_message("\n".join(lines), chat_id=chat_id)
            except Exception as exc:
                self.send_message(tr_text(lang, "check_error", id=t.id, err=exc), chat_id=chat_id)

    def maybe_send_transfer_suggestion(self, task: WatchTask, force: bool = False) -> bool:
        """如果某任务当天直达车次为 0，自动探测中转站并向该用户发送一键拆分双程监控卡片"""
        if task.transfer_suggested and not force:
            return False
        task.transfer_suggested = True
        self.store.save()

        suggestion = detect_best_transfer_hub(task.origin, task.destination, task.depart_date)
        if not suggestion:
            return False

        hub, leg1_cnt, leg2_cnt = suggestion
        lang = self.store.get_lang(task.owner_chat_id)
        text = tr_text(
            lang,
            "transfer_suggest_msg",
            id=task.id,
            orig=task.origin,
            dest=task.destination,
            date=task.depart_date,
            hub=hub,
            leg1_cnt=leg1_cnt,
            leg2_cnt=leg2_cnt,
        )
        kb = {
            "inline_keyboard": [
                [
                    {
                        "text": tr_text(lang, "transfer_btn_apply", hub=hub),
                        "callback_data": f"xfer:{task.id}:{hub}",
                    }
                ],
                [
                    {
                        "text": tr_text(lang, "transfer_btn_keep"),
                        "callback_data": f"xfer_keep:{task.id}",
                    }
                ],
            ]
        }
        return self.send_message(text, chat_id=task.owner_chat_id, reply_markup=kb)

    def handle_stations_search(self, chat_id: str, keyword: str) -> None:
        lang = self.store.get_lang(chat_id)
        stations = self.catalog.get_stations()
        kw = keyword.strip().upper()
        if not kw:
            sample = ", ".join(f"<code>{s}</code>" for s in POPULAR_STATIONS)
            self.send_message(tr_text(lang, "stations_help", sample=sample), chat_id=chat_id)
            return

        matches = [
            s for s in stations
            if kw in s.description.upper() or kw in s.state.upper() or kw == s.id
        ]
        if not matches:
            self.send_message(tr_text(lang, "stations_none", kw=keyword), chat_id=chat_id)
            return

        lines = [tr_text(lang, "stations_found", n=len(matches), kw=keyword)]
        for s in matches[:25]:
            svcs = "/".join(s.services) if s.services else "KTMB"
            lines.append(f"• <code>{s.description}</code> ({s.state}) — ID: {s.id} [{svcs}]")
        self.send_message("\n".join(lines), chat_id=chat_id)

    def poll_loop(self) -> None:
        self.init_bot_meta()
        while True:
            try:
                resp = requests.get(
                    f"{self.api_base}/getUpdates",
                    params={"offset": self.offset, "timeout": 25},
                    timeout=32,
                ).json()
                if not resp.get("ok"):
                    time.sleep(3)
                    continue
                for upd in resp.get("result", []):
                    self.offset = int(upd["update_id"]) + 1
                    self._dispatch_update(upd)
            except Exception:
                time.sleep(3)

    def _check_user_access(
        self,
        chat_id: str,
        name: str,
        username: str,
        tg_lang_code: str = "",
        incoming_text: str = "",
    ) -> Tuple[bool, bool]:
        """返回 (is_allowed, is_brand_new_user)"""
        profile, is_new = self.store.ensure_user(chat_id, name, username, tg_lang_code=tg_lang_code)

        if self.store.admin_chat_id == chat_id and not os.getenv("TELEGRAM_CHAT_ID"):
            update_env_value(ENV_PATH, "TELEGRAM_CHAT_ID", chat_id)

        if profile.blocked:
            return False, False

        if not profile.approved:
            tokens = incoming_text.strip().split()
            if len(tokens) >= 2 and tokens[0].lower().split("@")[0] in ("/start", "/join"):
                if tokens[1].strip() == self.store.invite_code:
                    profile.approved = True
                    self.store.save()
                    self.send_message(tr_text(profile.lang, "invite_ok"), chat_id=chat_id)
                    if self.store.admin_chat_id and chat_id != self.store.admin_chat_id:
                        self.send_message(f"👋 新朋友 <b>{profile.display_label()}</b> 已通过邀请口令加入！", chat_id=self.store.admin_chat_id)
                    return True, is_new

            self.send_message(tr_text(profile.lang, "invite_locked"), chat_id=chat_id)
            return False, False

        if is_new and self.store.admin_chat_id and chat_id != self.store.admin_chat_id:
            self.send_message(
                f"👋 你的朋友 <b>{profile.display_label()}</b> 刚刚启用了你的余票助手！",
                chat_id=self.store.admin_chat_id,
            )
        return True, is_new

    def _dispatch_update(self, upd: Dict[str, Any]) -> None:
        if "callback_query" in upd:
            cb = upd["callback_query"]
            cb_id = cb["id"]
            msg = cb.get("message") or {}
            chat_id = str((msg.get("chat") or {}).get("id") or "")
            from_u = cb.get("from") or {}
            name = str(from_u.get("first_name") or "User")
            uname = str(from_u.get("username") or "")
            tg_lang = str(from_u.get("language_code") or "")
            data = str(cb.get("data") or "")

            allowed, _ = self._check_user_access(chat_id, name, uname, tg_lang_code=tg_lang)
            if not chat_id or not allowed:
                self.answer_callback(cb_id, "Access Denied")
                return

            self.answer_callback(cb_id)
            self._handle_callback_data(chat_id, data)
            return

        msg = upd.get("message") or upd.get("edited_message")
        if not msg:
            return
        chat = msg.get("chat") or {}
        chat_id = str(chat.get("id") or "")
        from_u = msg.get("from") or chat
        name = str(from_u.get("first_name") or chat.get("first_name") or "User")
        uname = str(from_u.get("username") or chat.get("username") or "")
        tg_lang = str(from_u.get("language_code") or "")
        text = str(msg.get("text") or "").strip()
        if not chat_id or not text:
            return

        allowed, is_new = self._check_user_access(chat_id, name, uname, tg_lang_code=tg_lang, incoming_text=text)
        if not allowed:
            return

        # 全新用户首次发 /start 进来时，先弹双语选择卡片（选完立刻自动弹对应语言主菜单）
        if is_new and text.lower().startswith("/start"):
            self.send_language_picker(chat_id)
            return

        self._handle_text_message(chat_id, text)

    def _handle_callback_data(self, chat_id: str, data: str) -> None:
        if data.startswith("setlang:"):
            chosen = data.split(":", 1)[1]
            self.store.set_lang(chat_id, chosen)
            self.send_message(tr_text(chosen, "lang_switched"), chat_id=chat_id)
            self.send_menu(chat_id)
        elif data == "cmd:toggle_lang":
            self.send_language_picker(chat_id)
        elif data == "cmd:lang":
            self.send_language_picker(chat_id)
        elif data == "cmd:menu":
            self.sessions.pop(chat_id, None)
            self.send_menu(chat_id)
        elif data == "cmd:admin":
            self.sessions.pop(chat_id, None)
            self.send_admin_panel(chat_id)
        elif data == "adm:tasks":
            if self.store.is_admin(chat_id):
                self.send_admin_tasks(chat_id)
        elif data == "adm:toggle_mode":
            if self.store.is_admin(chat_id):
                self.store.access_mode = "code" if self.store.access_mode == "open" else "open"
                self.store.save()
                self.send_admin_panel(chat_id)
        elif data.startswith("adm:block:"):
            if self.store.is_admin(chat_id):
                target_cid = data.split(":", 2)[2]
                self.store.toggle_block_user(target_cid)
                self.send_admin_panel(chat_id)
        elif data == "cmd:add":
            self.start_add_wizard(chat_id, replace_all=False)
        elif data == "cmd:replace":
            self.start_add_wizard(chat_id, replace_all=True)
        elif data == "cmd:list":
            self.sessions.pop(chat_id, None)
            self.send_task_list_manager(chat_id)
        elif data == "cmd:check":
            threading.Thread(target=self.handle_immediate_check, args=(chat_id,), daemon=True).start()
        elif data == "cmd:pause":
            lang = self.store.get_lang(chat_id)
            self.store.set_user_paused(chat_id, True)
            self.send_message(tr_text(lang, "paused_msg"), chat_id=chat_id, reply_markup=self.main_menu_keyboard(chat_id))
        elif data == "cmd:resume":
            lang = self.store.get_lang(chat_id)
            self.store.set_user_paused(chat_id, False)
            self.wake_event.set()
            self.send_message(tr_text(lang, "resumed_msg"), chat_id=chat_id, reply_markup=self.main_menu_keyboard(chat_id))
        elif data == "cmd:cancel":
            lang = self.store.get_lang(chat_id)
            self.sessions.pop(chat_id, None)
            self.send_message(tr_text(lang, "cancelled"), chat_id=chat_id, reply_markup=self.main_menu_keyboard(chat_id))
        elif data.startswith("pick_orig:"):
            station_name = data.split(":", 1)[1]
            if chat_id not in self.sessions:
                self.sessions[chat_id] = {"step": "origin", "draft": {"replace_all": False}}
            self.handle_wizard_origin(chat_id, station_name)
        elif data.startswith("pick_dest:"):
            station_name = data.split(":", 1)[1]
            if chat_id in self.sessions and self.sessions[chat_id].get("step") == "destination":
                self.handle_wizard_destination(chat_id, station_name)
        elif data.startswith("tw:"):
            tw_val = data.split(":", 1)[1]
            if chat_id in self.sessions and self.sessions[chat_id].get("step") == "time_window":
                self.handle_wizard_time(chat_id, tw_val)
        elif data.startswith("seats:"):
            s_val = data.split(":", 1)[1]
            if chat_id in self.sessions and self.sessions[chat_id].get("step") == "seats":
                self.handle_wizard_seats(chat_id, s_val)
        elif data.startswith("toggle:"):
            tid = int(data.split(":", 1)[1])
            t = self.store.toggle_task(chat_id, tid)
            if t:
                self.send_task_list_manager(chat_id)
                if t.enabled:
                    self.wake_event.set()
        elif data.startswith("xfer:"):
            lang = self.store.get_lang(chat_id)
            _, tid_s, hub_name = data.split(":", 2)
            tid = int(tid_s)
            res = self.store.split_task_into_transfer(chat_id, tid, hub_name)
            if res:
                t1, t2 = res
                self.send_message(
                    tr_text(
                        lang,
                        "transfer_applied_ok",
                        id1=t1.id,
                        id2=t2.id,
                        orig=t1.origin,
                        hub=hub_name,
                        dest=t2.destination,
                        date=t1.depart_date,
                        tw=t1.time_window_str(lang),
                        seats=t1.min_seats,
                    ),
                    chat_id=chat_id,
                    reply_markup=self.main_menu_keyboard(chat_id),
                )
                self.wake_event.set()
            else:
                self.send_message(tr_text(lang, "task_not_found", id=tid), chat_id=chat_id)
        elif data.startswith(("ack:", "resume_task:", "del_alert:")):
            lang = self.store.get_lang(chat_id)
            action, tid_s = data.split(":", 1)
            try:
                tid = int(tid_s)
            except ValueError:
                return
            if action == "ack":
                # OK, noted：暂停这个任务的监控（不影响该用户的其他任务）
                t, _ = self.store.set_task_enabled(chat_id, tid, False)
                if t:
                    self.send_message(
                        tr_text(lang, "ack_paused_msg", id=t.id, orig=t.origin, dest=t.destination),
                        chat_id=chat_id,
                        reply_markup=self.alert_keyboard(chat_id, t.id, include_ack=False),
                    )
                else:
                    self.send_message(tr_text(lang, "task_not_found", id=tid), chat_id=chat_id)
            elif action == "resume_task":
                t, _ = self.store.set_task_enabled(chat_id, tid, True)
                if t:
                    self.wake_event.set()
                    self.send_message(
                        tr_text(lang, "task_resumed_msg", id=t.id, orig=t.origin, dest=t.destination),
                        chat_id=chat_id,
                        reply_markup=self.alert_keyboard(chat_id, t.id),
                    )
                else:
                    self.send_message(tr_text(lang, "task_not_found", id=tid), chat_id=chat_id)
            else:  # del_alert
                removed = self.store.remove_task(chat_id, tid)
                if removed:
                    self.send_message(
                        tr_text(lang, "task_deleted", id=removed.id, orig=removed.origin, dest=removed.destination),
                        chat_id=chat_id,
                        reply_markup=self.main_menu_keyboard(chat_id),
                    )
                else:
                    self.send_message(tr_text(lang, "task_not_found", id=tid), chat_id=chat_id)
        elif data.startswith("xfer_keep:"):
            lang = self.store.get_lang(chat_id)
            tid = int(data.split(":", 1)[1])
            self.send_message(tr_text(lang, "transfer_kept_msg", id=tid), chat_id=chat_id)
        elif data.startswith("del:"):
            lang = self.store.get_lang(chat_id)
            tid = int(data.split(":", 1)[1])
            removed = self.store.remove_task(chat_id, tid)
            if removed:
                self.send_message(
                    tr_text(lang, "task_deleted", id=removed.id, orig=removed.origin, dest=removed.destination),
                    chat_id=chat_id,
                )
            self.send_task_list_manager(chat_id)

    def _handle_text_message(self, chat_id: str, text: str) -> None:
        lang = self.store.get_lang(chat_id)
        if text.startswith("/"):
            parts = text.split(maxsplit=1)
            cmd = parts[0].lower().split("@")[0]
            arg = parts[1] if len(parts) > 1 else ""

            if cmd in ("/start", "/menu", "/help", "/join"):
                self.sessions.pop(chat_id, None)
                self.send_menu(chat_id)
            elif cmd in ("/lang", "/language"):
                self.sessions.pop(chat_id, None)
                a = arg.strip().lower()
                alias = {
                    "en": "en", "english": "en",
                    "zh": "zh", "cn": "zh", "chinese": "zh", "华语": "zh", "中文": "zh",
                    "ms": "ms", "my": "ms", "bm": "ms", "malay": "ms", "melayu": "ms", "bahasa": "ms",
                    "ja": "ja", "jp": "ja", "japanese": "ja", "日本語": "ja", "日语": "ja",
                }.get(a)
                if alias:
                    self.store.set_lang(chat_id, alias)
                    self.send_message(tr_text(alias, "lang_switched"), chat_id=chat_id)
                    self.send_menu(chat_id)
                else:
                    self.send_language_picker(chat_id)
            elif cmd == "/admin" and self.store.is_admin(chat_id):
                self.sessions.pop(chat_id, None)
                self.send_admin_panel(chat_id)
            elif cmd == "/admin_tasks" and self.store.is_admin(chat_id):
                self.sessions.pop(chat_id, None)
                self.send_admin_tasks(chat_id)
            elif cmd == "/setcode" and self.store.is_admin(chat_id):
                new_code = arg.strip()
                if not new_code:
                    self.send_message("Usage: <code>/setcode NEWCODE</code>", chat_id=chat_id)
                else:
                    self.store.invite_code = new_code
                    self.store.save()
                    self.send_message(f"✅ Invite code updated: <code>{new_code}</code>", chat_id=chat_id)
                    self.send_admin_panel(chat_id)
            elif cmd == "/add":
                self.start_add_wizard(chat_id, replace_all=False)
            elif cmd == "/replace":
                self.start_add_wizard(chat_id, replace_all=True)
            elif cmd == "/quick":
                self.sessions.pop(chat_id, None)
                self.handle_quick_command(chat_id, arg)
            elif cmd == "/list":
                self.sessions.pop(chat_id, None)
                self.send_task_list_manager(chat_id)
            elif cmd == "/check":
                threading.Thread(target=self.handle_immediate_check, args=(chat_id,), daemon=True).start()
            elif cmd == "/stations":
                self.handle_stations_search(chat_id, arg)
            elif cmd == "/del" and arg.strip().lstrip("#").isdigit():
                tid = int(arg.strip().lstrip("#"))
                removed = self.store.remove_task(chat_id, tid)
                msg = (
                    tr_text(lang, "task_deleted", id=tid, orig=removed.origin, dest=removed.destination)
                    if removed
                    else tr_text(lang, "task_not_found", id=tid)
                )
                self.send_message(msg, chat_id=chat_id)
                self.send_task_list_manager(chat_id)
            elif cmd == "/pause":
                self.store.set_user_paused(chat_id, True)
                self.send_message(tr_text(lang, "paused_msg"), chat_id=chat_id)
            elif cmd == "/resume":
                self.store.set_user_paused(chat_id, False)
                self.wake_event.set()
                self.send_message(tr_text(lang, "resumed_msg"), chat_id=chat_id)
            elif cmd == "/cancel":
                self.sessions.pop(chat_id, None)
                self.send_message(tr_text(lang, "cancelled"), chat_id=chat_id, reply_markup=self.main_menu_keyboard(chat_id))
            else:
                self.send_menu(chat_id)
            return

        if chat_id in self.sessions:
            step = self.sessions[chat_id].get("step")
            if step == "origin":
                self.handle_wizard_origin(chat_id, text)
            elif step == "destination":
                self.handle_wizard_destination(chat_id, text)
            elif step == "date":
                self.handle_wizard_date(chat_id, text)
            elif step == "time_window":
                self.handle_wizard_time(chat_id, text)
            elif step == "seats":
                self.handle_wizard_seats(chat_id, text)
            return

        self.send_menu(chat_id)


# ==========================================
# 本地命令行交互向导 (管理员账户)
# ==========================================

def run_cli_wizard(store: WatchlistStore, catalog: StationCatalogCache) -> None:
    owner_id = store.admin_chat_id or "local_owner"
    print("==========================================================")
    print("🛠  KTMB ETS 监控任务本地配置向导 (管理员账户)")
    print("==========================================================")
    tasks = store.list_user_tasks(owner_id)
    if tasks:
        print("你当前已有的监控任务：")
        for t in tasks:
            st = "启用" if t.enabled else "暂停"
            print(f"  [#{t.id}] ({st}) {t.origin} -> {t.destination} | {t.depart_date} | {t.time_window_str('zh')} | >={t.min_seats}张")
    print("\n请选择操作：")
    print("  1. 新增一条监控路线")
    print("  2. 替换我的现有路线")
    print("  3. 删除指定任务")
    print("  0. 退出向导")

    choice = input("\n请输入编号 [默认 1]: ").strip() or "1"
    if choice == "0":
        return
    if choice == "3":
        tid_s = input("请输入要删除的任务编号 (如 1): ").strip().lstrip("#")
        if tid_s.isdigit() and store.remove_task(owner_id, int(tid_s), is_admin_override=True):
            print(f"✅ 已删除任务 #{tid_s}")
        else:
            print("❌ 未找到该任务编号。")
        return

    replace_all = (choice == "2")

    while True:
        orig_in = input("\n1) 请输入出发站英文名 (如 Seremban / KL Sentral): ").strip()
        if not orig_in:
            continue
        st_orig, sugs = catalog.validate_or_suggest(orig_in)
        if st_orig:
            print(f"   ✅ 已匹配出发站: {st_orig.description}")
            break
        if sugs:
            print("   🤔 候选车站: " + ", ".join(s.description for s in sugs[:6]))
        else:
            print("   ❌ 找不到该车站。")

    while True:
        dest_in = input("\n2) 请输入到达站英文名 (如 Kempas Baru / Butterworth): ").strip()
        if not dest_in:
            continue
        st_dest, sugs = catalog.validate_or_suggest(dest_in)
        if st_dest and st_dest.id != st_orig.id:
            print(f"   ✅ 已匹配到达站: {st_dest.description}")
            break
        print("   ❌ 站名有误或与出发站相同。")

    while True:
        date_in = input("\n3) 请输入出发日期 (如 2027-02-10 或 10/2/2027): ").strip()
        iso_date = normalize_date_input(date_in)
        if iso_date:
            break
        print("   ❌ 日期格式有误。")

    while True:
        tw_in = input("\n4) 请输入时间范围 [回车默认全天 all；或 08:00-18:00 / <18:00]: ").strip() or "all"
        tw_pair = parse_time_range_input(tw_in)
        if tw_pair:
            break
        print("   ❌ 时间格式有误。")

    seats_in = input("\n5) 最少需要几张余票？[回车默认 1]: ").strip() or "1"
    seats = int(seats_in) if seats_in.isdigit() and int(seats_in) >= 1 else 1

    task = store.add_task(
        owner_chat_id=owner_id,
        origin=st_orig.description,
        destination=st_dest.description,
        depart_date=iso_date,
        min_depart_time=tw_pair[0],
        max_depart_time=tw_pair[1],
        min_seats=seats,
        replace_user_tasks=replace_all,
    )
    print(f"\n🎉 保存成功！任务 #{task.id}: {task.origin} -> {task.destination} ({task.depart_date})")


# ==========================================
# 双语余票推送格式化与智能合并巡检主循环
# ==========================================

def format_alert_message(
    task: WatchTask,
    matched: List[TrainOption],
    lang: str,
    newly_added_nos: Optional[set[str]] = None,
) -> str:
    new_set = newly_added_nos or set()
    lines = [
        tr_text(
            lang,
            "alert_header",
            id=task.id,
            orig=task.origin,
            dest=task.destination,
            date=task.depart_date,
            tw=task.time_window_str(lang),
        )
    ]
    for tr in matched:
        oku_note = tr_text(lang, "alert_oku_ex") if tr.excludes_oku else tr_text(lang, "alert_oku_inc")
        new_badge = tr_text(lang, "alert_new_badge") if tr.train_no in new_set else ""
        lines.append(
            tr_text(
                lang,
                "alert_train_item",
                svc=tr.service,
                no=f"{tr.train_no}{new_badge}",
                dep=tr.departure,
                arr=tr.arrival,
                dur=tr.duration_text,
                seats=tr.seats_available,
                oku_note=oku_note,
                fare=tr.fare_text,
            )
        )
        lines.append("")

    lines.append(
        tr_text(
            lang,
            "alert_footer",
            url=KITS_BASE_URL,
            ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    return "\n".join(lines)


def format_new_schedule_message(task: WatchTask, new_trains: List[TrainOption], lang: str) -> str:
    """当预设时段内出现之前没有的新增班次/加班车（即便暂未放票余票为0）时生成专项提醒"""
    lines = [
        tr_text(
            lang,
            "new_schedule_header",
            id=task.id,
            orig=task.origin,
            dest=task.destination,
            date=task.depart_date,
            tw=task.time_window_str(lang),
        )
    ]
    for tr in new_trains:
        if tr.seats_available >= task.min_seats:
            seat_st = tr_text(lang, "new_schedule_seats_avail", seats=tr.seats_available)
        else:
            seat_st = tr_text(lang, "new_schedule_seats_zero")
        lines.append(
            tr_text(
                lang,
                "new_schedule_item",
                svc=tr.service,
                no=tr.train_no,
                dep=tr.departure,
                arr=tr.arrival,
                dur=tr.duration_text,
                seat_status=seat_st,
                fare=tr.fare_text,
            )
        )
        lines.append("")

    lines.append(
        tr_text(
            lang,
            "alert_footer",
            url=KITS_BASE_URL,
            ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="KTMB ETS 多用户双语共享余票监控助手")
    parser.add_argument("--once", action="store_true", help="单次执行巡检并退出")
    parser.add_argument("--wizard", action="store_true", help="启动本地控制台交互向导")
    parser.add_argument("--ci", action="store_true", help="GitHub Actions 兜底模式：云端主进程心跳正常则自动跳过")
    parser.add_argument("--max-runtime", type=int, default=0, help="运行指定秒数后自动退出（CI 模式用）")
    args = parser.parse_args()

    file_cfg = load_dotenv(ENV_PATH)
    env_cfg = dict(os.environ)  # 云端用环境变量配置，本地 .env 优先
    env_cfg.update(file_cfg)

    if args.ci and not state_sync.enabled():
        print("❌ CI 兜底模式需要 STATE_GIST_ID / STATE_GIST_TOKEN，否则会用空状态运行。已退出。", flush=True)
        return
    if args.ci and state_sync.enabled():
        age = state_sync.heartbeat_age()
        if age is not None and age < 720:
            print(f"☁️ 云端主进程心跳正常（{int(age)}s 前），本次兜底任务跳过，避免抢占机器人。", flush=True)
            return
        print("⚠️ 未发现新鲜的云端心跳，GitHub Actions 兜底接管本轮巡检。", flush=True)

    # 云端启动时从 Gist 恢复上次保存的任务与用户数据
    if state_sync.enabled():
        remote = state_sync.pull_file("watchlist.json")
        if remote:
            WATCHLIST_PATH.write_text(remote, encoding="utf-8")
            print("☁️ 已从 Gist 恢复 watchlist.json", flush=True)
    deadline = (time.time() + args.max_runtime) if args.max_runtime else None
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    raw_interval = int(os.getenv("CHECK_INTERVAL_SECONDS", "68").strip() or "68")
    # 自动将旧版 Blueprint 默认注入的 210 秒平滑升级为 68 秒黄金安全档（约 1 分钟级）
    if raw_interval == 210:
        raw_interval = 68
    interval = max(55, raw_interval)
    ktmb_cookie = os.getenv("KTMB_COOKIE", "").strip()
    assume_oku_baseline = os.getenv("ASSUME_OKU_BASELINE", "1").strip().lower() in ("1", "true", "yes")

    store = WatchlistStore(WATCHLIST_PATH, env_cfg)
    catalog = StationCatalogCache()

    if args.wizard:
        run_cli_wizard(store, catalog)
        return

    wake_event = threading.Event()
    bot: Optional[TelegramBotController] = None

    if token:
        bot = TelegramBotController(
            token=token,
            store=store,
            catalog=catalog,
            ktmb_cookie=ktmb_cookie,
            assume_oku_baseline=assume_oku_baseline,
            wake_event=wake_event,
        )

    print("==========================================================")
    print("🚆 KTMB ETS 智能余票监控助手 (多用户中英双语版)")
    print(f"👥 当前用户 : {len(store.users)} 人 | 总任务数: {len(store.tasks)} 个")
    print(f"🌐 支持语言 : 华语版 (中文) & English (每人独立设置)")
    print(f"⏱ 轮询间隔 : 约 {interval} 秒（相同路线/日期自动合并查询防封 IP）")
    print("==========================================================", flush=True)

    if not args.ci:
        port = os.getenv("PORT", "").strip()
        if port.isdigit():
            state_sync.start_health_server(int(port))
        public_url = os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or ""
        if public_url:
            state_sync.start_self_ping(public_url)

    if not args.once and bot:
        poll_thread = threading.Thread(target=bot.poll_loop, daemon=True)
        poll_thread.start()
        if store.admin_chat_id and not args.ci:
            bot.send_menu(store.admin_chat_id)

    REMIND_COOLDOWN_SECONDS = 1800
    consecutive_errors = 0
    round_no = 0

    while True:
        if deadline and time.time() >= deadline:
            break
        wake_event.clear()
        if not args.ci:
            state_sync.heartbeat(f"primary {BUILD_TAG}")
        active_tasks = store.list_all_active_tasks()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not active_tasks:
            print(f"[{now_str}] 📭 当前没有活跃中的监控任务，等待用户添加或恢复...", flush=True)
            if args.once:
                break
            wake_event.wait(timeout=60)
            continue

        grouped_routes: Dict[Tuple[str, str, str], List[WatchTask]] = {}
        for t in active_tasks:
            key = (t.origin.upper(), t.destination.upper(), t.depart_date)
            grouped_routes.setdefault(key, []).append(t)

        round_no += 1
        print(
            f"\n[{now_str}] 第 {round_no} 轮巡检（活跃任务 {len(active_tasks)} 个 -> 智能合并为 {len(grouped_routes)} 次请求）...",
            flush=True,
        )

        for idx, ((orig, dest, d_date), route_tasks) in enumerate(grouped_routes.items()):
            min_pax_query = min(t.min_seats for t in route_tasks)
            print(f"  -> 查询路线: {orig} -> {dest} | {d_date} (覆盖 {len(route_tasks)} 个用户任务)", flush=True)
            try:
                all_trains = fetch_route_trains(
                    origin=orig,
                    destination=dest,
                    depart_date=d_date,
                    pax=min_pax_query,
                    ktmb_cookie=ktmb_cookie,
                    assume_oku_baseline=assume_oku_baseline,
                )
                consecutive_errors = 0

                for task in route_tasks:
                    u = store.users.get(task.owner_chat_id)
                    u_name = u.name if u else task.owner_chat_id
                    u_lang = store.get_lang(task.owner_chat_id)
                    in_window, available = filter_trains_for_task(all_trains, task)

                    # === 0) 若当天直达车次为 0 趟，自动探测中转站并向用户推送一键拆分双程监控建议 ===
                    if not all_trains and not task.transfer_suggested and bot and task.owner_chat_id != "local_owner":
                        print(f"     🔀 [{u_name} #{task.id}] 直达车次为 0，正在自动探测最佳换乘枢纽...", flush=True)
                        if bot.maybe_send_transfer_suggestion(task):
                            print(f"     📨 已向 {u_name} 推送一键中转拆分建议卡片！", flush=True)

                    # === 1) 检测预设时段内是否有官方新增班次 / 加班车 (Tren Tambahan) ===
                    current_window_nos = [tr.train_no for tr in in_window]
                    newly_added_trains: List[TrainOption] = []
                    if not task.baseline_initialized:
                        # 首次扫描该任务：记录当前时段内的已知车次作为基线，不误报旧车次
                        task.known_trains = list(dict.fromkeys(current_window_nos))
                        task.baseline_initialized = True
                        store.save()
                        print(
                            f"     📌 [{u_name} #{task.id}] 已建立时段内班次基线 ({len(task.known_trains)} 趟): {', '.join(task.known_trains) or '暂无'}",
                            flush=True,
                        )
                    else:
                        known_set = set(task.known_trains)
                        newly_added_trains = [tr for tr in in_window if tr.train_no not in known_set]
                        if newly_added_trains:
                            for tr in newly_added_trains:
                                task.known_trains.append(tr.train_no)
                            store.save()
                            new_nos_str = ", ".join(f"{t.service}-{t.train_no}({t.departure})" for t in newly_added_trains)
                            print(f"     ✨ [{u_name} #{task.id}] 检测到官方新增班次: {new_nos_str}！", flush=True)
                            if store.is_admin(task.owner_chat_id):
                                play_local_alert_beep()

                            # 仅当新班次中存在“暂未放票(0张)”或尚未被下方余票通知完全覆盖时，单独发送新增班次提醒；
                            # 或者一律第一时间发送专项「✨检测到官方新增班次」通知，确保哪怕 0 张预告也能第一时间知道！
                            if bot and task.owner_chat_id != "local_owner":
                                new_sched_html = format_new_schedule_message(task, newly_added_trains, lang=u_lang)
                                bot.send_message(
                                    new_sched_html,
                                    chat_id=task.owner_chat_id,
                                    reply_markup=bot.alert_keyboard(task.owner_chat_id, task.id),
                                )

                    newly_added_no_set = {tr.train_no for tr in newly_added_trains}

                    # === 2) 检测预设时段内是否有可买余票 ===
                    if available:
                        sig = "|".join(f"{t.train_no}:{t.seats_available}" for t in available)
                        elapsed = time.time() - task.last_notified_ts
                        print(f"     🎉 [{u_name} 的任务 #{task.id}] 发现 {len(available)} 趟有票车次！", flush=True)

                        if store.is_admin(task.owner_chat_id):
                            play_local_alert_beep()

                        if sig != task.last_notified_sig or elapsed >= REMIND_COOLDOWN_SECONDS:
                            if bot and task.owner_chat_id != "local_owner":
                                alert_html = format_alert_message(
                                    task,
                                    available,
                                    lang=u_lang,
                                    newly_added_nos=newly_added_no_set,
                                )
                                if bot.send_message(
                                    alert_html,
                                    chat_id=task.owner_chat_id,
                                    reply_markup=bot.alert_keyboard(task.owner_chat_id, task.id),
                                ):
                                    print(f"     📨 已精准推送给 {u_name} ({u_lang.upper()})", flush=True)
                            task.last_notified_sig = sig
                            task.last_notified_ts = time.time()
                    else:
                        task.last_notified_sig = ""
                        print(
                            f"     ⏳ [{u_name} #{task.id}] 目标时段 {len(in_window)} 趟车当前余票为 0。",
                            flush=True,
                        )

            except KitsQueryError as exc:
                consecutive_errors += 1
                print(f"     ⚠️ 查询提示: {exc}", flush=True)
            except Exception as exc:
                consecutive_errors += 1
                print(f"     ❌ 网络异常: {exc}", flush=True)

            if idx < len(grouped_routes) - 1:
                time.sleep(random.uniform(2.5, 4.5))

        if args.once:
            break

        # 智能动态防封间隔：
        # 1~4 条路线保持 ~68s (抖动后 60~83s，约 1 分钟一刷)；若路线超过 4 条，每多 1 条自动 +12s，确保总请求速率绝不触发风控
        extra_route_pad = max(0, len(grouped_routes) - 4) * 12
        effective_base = interval + extra_route_pad
        backoff_mult = min(3.5, 1.0 + (0.4 * consecutive_errors))
        jitter = random.uniform(-8, 15)
        sleep_sec = max(55, int(effective_base * backoff_mult + jitter))
        print(f"💤 本轮巡检完成，下次将在 {sleep_sec} 秒后进行...", flush=True)
        wait_for = min(sleep_sec, max(1.0, deadline - time.time())) if deadline else sleep_sec
        wake_event.wait(timeout=wait_for)

    # 定时退出（CI）时：确认已处理的 Telegram 更新，避免下次重复处理，并把状态刷回 Gist
    if bot and deadline:
        try:
            requests.get(f"{bot.api_base}/getUpdates", params={"offset": bot.offset, "timeout": 0}, timeout=10)
        except Exception:
            pass
    store.save()
    state_sync.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 已手动停止余票监控。")
        sys.exit(0)
