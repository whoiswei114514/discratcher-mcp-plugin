# SPDX-License-Identifier: LicenseRef-GPLv3-NC-1.0
"""Unit and transport tests for discratcher-mcp-plugin."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unittest
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import mcp_server  # noqa: E402


class MockDiscratcherBridge:
    """In-process mock of Discratcher's Local Bridge REST server."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return

            def _reply(self, code: int, body) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                parent.calls.append(("GET", self.path, None))
                if self.path == "/health":
                    self._reply(200, {"ok": True, "app": "Discratcher", "port": parent.port})
                elif self.path == "/status":
                    self._reply(200, {"bridge": {"running": True, "port": parent.port}, "hasScene": True})
                elif self.path == "/scene":
                    self._reply(200, {"hasScene": True, "scene": {"version": 3, "positions": []}})
                elif self.path == "/presets":
                    self._reply(200, [{"id": "dvd-1", "name": "Test DVD", "media": "dvd"}])
                elif self.path == "/drives":
                    self._reply(200, [{"id": "G:", "disc": "blank", "mediaType": "DVD-R"}])
                elif self.path == "/burn/status":
                    self._reply(200, {"running": False, "phase": "idle"})
                elif self.path == "/plugins":
                    self._reply(200, [{"manifest": {"id": "demo-plugin", "version": "1.0.0"}, "enabled": True}])
                elif self.path == "/plugins/importers":
                    self._reply(200, [{"pluginId": "demo-plugin", "extensions": ["blend"]}])
                else:
                    self._reply(404, {"error": f"Unknown GET {self.path}"})

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}") if length else {}
                parent.calls.append(("POST", self.path, payload))
                if self.path == "/render-preview":
                    self._reply(
                        200,
                        {
                            "width": 384,
                            "height": 384,
                            "meanLuma": 0.42,
                            "pngBase64": "iVBORw0KGgo=",
                        },
                    )
                elif self.path == "/plugins/refresh":
                    self._reply(200, {"manifest": {"id": payload["id"]}, "status": {"ok": True}})
                elif self.path == "/plugins/install":
                    self._reply(200, {"manifest": {"id": "installed-ext", "version": "1.0.0"}, "source": payload.get("source")})
                elif self.path == "/plugins/remove":
                    self._reply(200, {"ok": True, "id": payload["id"], "removed": True})
                elif self.path == "/plugins/launch":
                    self._reply(200, {"ok": True, "id": payload["id"], "target": payload.get("target")})
                elif self.path == "/plugins/action":
                    self._reply(200, {"ok": True, "copyText": "copied!"})
                else:
                    self._reply(200, {"ok": True, "path": self.path, "payload": payload})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "MockDiscratcherBridge":
        self.thread.start()
        return self

    def __exit__(self, *args) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class DiscratcherMcpTests(unittest.TestCase):
    def test_tools_and_resources_inventory(self) -> None:
        tools = mcp_server.mcp_tools_list()
        self.assertEqual(len(tools), 32)
        names = [t["name"] for t in tools]
        self.assertEqual(len(set(names)), 32)
        for expected in [
            "discratcher_status",
            "discratcher_render_preview",
            "discratcher_burn_design",
            "discratcher_list_plugins",
            "discratcher_install_plugin",
            "discratcher_update_plugin",
            "discratcher_remove_plugin",
            "discratcher_set_plugin_enabled",
            "discratcher_set_plugin_host_path",
            "discratcher_deploy_plugin_addon",
            "discratcher_launch_plugin",
            "discratcher_import_plugin_file",
        ]:
            self.assertIn(expected, names)

        resources = mcp_server.mcp_resources_list()
        self.assertEqual(len(resources), 5)
        self.assertIn("discratcher://plugins", [r["uri"] for r in resources])

    def test_all_tools_and_resources_via_mock_bridge(self) -> None:
        with MockDiscratcherBridge() as bridge:
            srv = mcp_server.DiscratcherMcpServer(mcp_server.BridgeClient(bridge.url))

            # initialize & notifications
            init = srv.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertEqual(init["result"]["protocolVersion"], mcp_server.MCP_PROTOCOL_VERSION)
            self.assertIsNone(srv.handle_rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}))

            # resources
            for uri in [r["uri"] for r in mcp_server.mcp_resources_list()]:
                res = srv.handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": uri}})
                self.assertIn("contents", res["result"])

            # render preview emits text + png image block
            preview = srv.handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "discratcher_render_preview", "arguments": {"turnDeg": 15}},
                }
            )
            content = preview["result"]["content"]
            self.assertEqual(len(content), 2)
            self.assertEqual(content[0]["type"], "text")
            self.assertEqual(content[1]["type"], "image")
            self.assertEqual(content[1]["mimeType"], "image/png")

            # plugin management tools
            srv.call_tool("discratcher_list_plugins", {"refreshStatus": True})
            srv.call_tool("discratcher_install_plugin", {"source": "whoiswei114514/discratcher-blender-bridge"})
            srv.call_tool("discratcher_update_plugin", {"id": "installed-ext"})
            srv.call_tool("discratcher_set_plugin_enabled", {"id": "installed-ext", "enabled": True})
            srv.call_tool("discratcher_set_plugin_host_path", {"id": "installed-ext", "path": "/opt/app"})
            srv.call_tool("discratcher_deploy_plugin_addon", {"id": "installed-ext", "action": "install"})
            srv.call_tool("discratcher_launch_plugin", {"id": "installed-ext", "kind": "launch", "target": "default"})
            srv.call_tool("discratcher_launch_plugin", {"id": "installed-ext", "kind": "custom", "actionId": "copy-config"})
            srv.call_tool("discratcher_import_plugin_file", {})
            srv.call_tool("discratcher_import_plugin_file", {"filePath": "/tmp/demo.blend"})
            srv.call_tool("discratcher_remove_plugin", {"id": "installed-ext", "uninstallHost": True})
            srv.call_tool("discratcher_burn_design", {"cancel": True})

            called_routes = [(m, p) for m, p, _ in bridge.calls]
            self.assertIn(("POST", "/plugins/install"), called_routes)
            self.assertIn(("POST", "/plugins/install-addon"), called_routes)
            self.assertIn(("POST", "/plugins/action"), called_routes)
            self.assertIn(("GET", "/plugins/importers"), called_routes)
            self.assertIn(("POST", "/plugins/import-file"), called_routes)
            self.assertIn(("POST", "/burn/cancel"), called_routes)

    def test_stdio_and_http_transports(self) -> None:
        with MockDiscratcherBridge() as bridge:
            # 1. stdio subprocess
            proc = subprocess.run(
                [sys.executable, os.path.join(ROOT, "mcp_server.py"), "--stdio", "--bridge-url", bridge.url],
                input=(
                    json.dumps({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {}})
                    + "\n"
                    + json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "discratcher_status", "arguments": {}}})
                    + "\n"
                ),
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0]["id"], 10)
            self.assertEqual(lines[1]["result"]["isError"], False)

            # 2. Streamable HTTP server
            srv = mcp_server.DiscratcherMcpServer(mcp_server.BridgeClient(bridge.url))
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.make_http_handler(srv))
            port = httpd.server_address[1]
            th = threading.Thread(target=httpd.serve_forever, daemon=True)
            th.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                    health = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(health["ok"])
                    self.assertTrue(health["bridgeConnected"])

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/mcp",
                    data=json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/list", "params": {}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, HTTPStatus.OK)
                    body = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(len(body["result"]["tools"]), 32)
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
