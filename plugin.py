# SPDX-License-Identifier: LicenseRef-GPLv3-NC-1.0
"""Cross-platform Schema v1 runner for discratcher-mcp-plugin (macOS / Linux)."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

PLUGIN_DIR = os.environ.get("DISCRATCHER_PLUGIN_DIR") or os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.environ.get("DISCRATCHER_CACHE_DIR") or os.path.join(tempfile.gettempdir(), "discratcher-mcp-plugin")
PID_FILE = os.path.join(CACHE_DIR, "mcp-http.pid")
LOG_FILE = os.path.join(CACHE_DIR, "mcp-http.log")
SERVER_SCRIPT = os.path.join(PLUGIN_DIR, "mcp_server.py")
HTTP_PORT = 47831
HTTP_URL = f"http://127.0.0.1:{HTTP_PORT}/mcp"


def _emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _daemon_pid() -> int | None:
    if not os.path.isfile(PID_FILE):
        return None
    try:
        pid = int(open(PID_FILE, "r", encoding="utf-8").read().strip())
        os.kill(pid, 0)
        return pid
    except Exception:
        try:
            os.remove(PID_FILE)
        except OSError:
            pass
        return None


def _http_healthy() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", HTTP_PORT), timeout=0.15):
            pass
    except OSError:
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{HTTP_PORT}/health", timeout=0.5) as resp:
            return bool(json.loads(resp.read().decode("utf-8")).get("ok"))
    except Exception:
        return False


def main() -> int:
    os.makedirs(CACHE_DIR, exist_ok=True)
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    py = sys.executable

    if action == "status":
        http_up = _daemon_pid() is not None or _http_healthy()
        _emit(
            {
                "ok": True,
                "hostDetected": True,
                "hostPath": py,
                "addonInstalled": os.path.isfile(SERVER_SCRIPT),
                "launchTargets": ["http-server"],
                "detail": f"Python ready; HTTP MCP listening at {HTTP_URL}"
                if http_up
                else "Python ready for stdio MCP (HTTP daemon stopped)",
                "detailZh": f"Python 已就緒；HTTP MCP 運行於 {HTTP_URL}"
                if http_up
                else "stdio MCP 已就緒（HTTP 背景服務未啟動）",
            }
        )
        return 0

    if action in ("launch", "start-http"):
        if _daemon_pid() is not None or _http_healthy():
            _emit(
                {
                    "ok": True,
                    "url": HTTP_URL,
                    "message": f"MCP HTTP server already running at {HTTP_URL}",
                    "messageZh": f"MCP HTTP 服務已運行於 {HTTP_URL}",
                }
            )
            return 0
        log_fh = open(LOG_FILE, "ab")
        proc = subprocess.Popen(
            [py, SERVER_SCRIPT, "--http", "--host", "127.0.0.1", "--port", str(HTTP_PORT)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=log_fh,
            start_new_session=True,
        )
        with open(PID_FILE, "w", encoding="ascii") as fh:
            fh.write(str(proc.pid))
        time.sleep(0.25)
        _emit(
            {
                "ok": True,
                "pid": proc.pid,
                "url": HTTP_URL,
                "message": f"Started MCP HTTP server at {HTTP_URL}",
                "messageZh": f"已啟動 MCP HTTP 服務：{HTTP_URL}",
            }
        )
        return 0

    if action == "stop-http":
        pid = _daemon_pid()
        if pid is not None:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
            try:
                os.remove(PID_FILE)
            except OSError:
                pass
            _emit({"ok": True, "message": "Stopped MCP HTTP server", "messageZh": "已停止 MCP HTTP 服務"})
        else:
            _emit(
                {
                    "ok": True,
                    "message": "MCP HTTP server is not running",
                    "messageZh": "MCP HTTP 服務目前未啟動",
                }
            )
        return 0

    if action == "copy-stdio-config":
        snippet = json.dumps(
            {"mcpServers": {"discratcher": {"command": py, "args": [SERVER_SCRIPT, "--stdio"]}}},
            indent=2,
        )
        _emit(
            {
                "ok": True,
                "copyText": snippet,
                "message": "Copied stdio MCP configuration to clipboard",
                "messageZh": "已複製 stdio MCP 設定 JSON 到剪貼簿",
            }
        )
        return 0

    if action == "copy-http-config":
        snippet = json.dumps({"mcpServers": {"discratcher": {"url": HTTP_URL}}}, indent=2)
        _emit(
            {
                "ok": True,
                "copyText": snippet,
                "message": f"Copied HTTP MCP configuration ({HTTP_URL}) to clipboard",
                "messageZh": f"已複製 HTTP MCP 設定（{HTTP_URL}）到剪貼簿",
            }
        )
        return 0

    _emit({"ok": False, "error": f"Unknown action: {action}"})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
