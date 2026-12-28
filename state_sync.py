"""
云端部署辅助模块：
1. Gist 状态同步：把 watchlist.json 备份到你的私密 GitHub Gist，云端容器重启/休眠后自动恢复，数据不丢。
2. 心跳 (heartbeat)：云端主进程定期写入心跳；GitHub Actions 兜底任务发现心跳新鲜就自动跳过，避免两边抢同一个机器人。
3. 健康检查 HTTP 服务 + 自 ping 保活（Render/Koyeb 等免费平台需要）。
所有功能仅在设置了对应环境变量时启用，本地运行完全不受影响。
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional

import requests

API = "https://api.github.com"
_lock = threading.Lock()
_pending: Dict[str, str] = {}
_worker_running = False


def enabled() -> bool:
    return bool(os.getenv("STATE_GIST_TOKEN") and os.getenv("STATE_GIST_ID"))


def _headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {os.getenv('STATE_GIST_TOKEN', '')}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def pull_file(name: str) -> Optional[str]:
    if not enabled():
        return None
    try:
        r = requests.get(f"{API}/gists/{os.environ['STATE_GIST_ID']}", headers=_headers(), timeout=20)
        if r.status_code != 200:
            print(f"[state_sync] pull 失败 HTTP {r.status_code}", flush=True)
            return None
        f = (r.json().get("files") or {}).get(name)
        if not f:
            return None
        if f.get("truncated") and f.get("raw_url"):
            return requests.get(f["raw_url"], headers=_headers(), timeout=20).text
        return f.get("content")
    except Exception as exc:
        print(f"[state_sync] pull 异常: {exc}", flush=True)
        return None


def _push_now(files: Dict[str, str]) -> bool:
    try:
        payload = {"files": {k: {"content": v} for k, v in files.items()}}
        r = requests.patch(
            f"{API}/gists/{os.environ['STATE_GIST_ID']}", headers=_headers(), json=payload, timeout=25
        )
        if r.status_code != 200:
            print(f"[state_sync] push 失败 HTTP {r.status_code}: {r.text[:120]}", flush=True)
            return False
        return True
    except Exception as exc:
        print(f"[state_sync] push 异常: {exc}", flush=True)
        return False


def _worker() -> None:
    global _worker_running
    while True:
        with _lock:
            if not _pending:
                _worker_running = False
                return
            batch = dict(_pending)
            _pending.clear()
        if not _push_now(batch):
            with _lock:
                for k, v in batch.items():
                    _pending.setdefault(k, v)
            time.sleep(10)
        time.sleep(1)


def schedule_push(name: str, content: str) -> None:
    """异步合并推送，连续多次保存只推最新一份。"""
    global _worker_running
    if not enabled():
        return
    with _lock:
        _pending[name] = content
        if _worker_running:
            return
        _worker_running = True
    threading.Thread(target=_worker, daemon=True).start()


def flush(timeout: float = 30.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        with _lock:
            if not _pending and not _worker_running:
                return
        time.sleep(0.3)


def heartbeat(source: str = "primary") -> None:
    schedule_push("heartbeat.json", json.dumps({"ts": time.time(), "source": source}))


def heartbeat_age() -> Optional[float]:
    raw = pull_file("heartbeat.json")
    if not raw:
        return None
    try:
        return time.time() - float(json.loads(raw)["ts"])
    except Exception:
        return None


def start_health_server(port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            body = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_HEAD = do_GET  # noqa: N815

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[keepalive] 健康检查服务已监听 0.0.0.0:{port}", flush=True)


def start_self_ping(url: str, interval: int = 600) -> None:
    def loop() -> None:
        while True:
            time.sleep(interval)
            try:
                requests.get(url, timeout=20)
            except Exception:
                pass

    threading.Thread(target=loop, daemon=True).start()
    print(f"[keepalive] 已启用自 ping: {url}（每 {interval}s）", flush=True)
