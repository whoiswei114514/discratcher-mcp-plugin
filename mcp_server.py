# SPDX-License-Identifier: LicenseRef-GPLv3-NC-1.0
"""Standalone MCP server (stdio + Streamable HTTP) for Discratcher Local Bridge REST API."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

SERVER_NAME = "discratcher-mcp-plugin"
SERVER_VERSION = "1.0.0"
MCP_PROTOCOL_VERSION = "2024-11-05"
DEFAULT_HTTP_HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 47831
DEFAULT_BRIDGE_PORTS = range(47821, 47831)
APP_ID = "dev.popcornboom.discratcher"


class BridgeError(RuntimeError):
    """Raised when the Discratcher Local Bridge returns an error or cannot be reached."""


def _candidate_bridge_files() -> list[str]:
    candidates: list[str] = []
    env_file = os.environ.get("DISCRATCHER_BRIDGE_JSON", "").strip()
    if env_file:
        candidates.append(env_file)
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            candidates.append(os.path.join(appdata, APP_ID, "bridge.json"))
    elif sys.platform == "darwin":
        home = os.path.expanduser("~")
        candidates.append(
            os.path.join(home, "Library", "Application Support", APP_ID, "bridge.json")
        )
    else:
        xdg = os.environ.get("XDG_DATA_HOME", "").strip() or os.path.join(
            os.path.expanduser("~"), ".local", "share"
        )
        candidates.append(os.path.join(xdg, APP_ID, "bridge.json"))
    return candidates


def _http_json(
    url: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> Any:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
            msg = body.get("error") or raw
        except Exception:
            msg = raw or str(err)
        raise BridgeError(f"HTTP {err.code} from bridge ({url}): {msg}") from err
    except urllib.error.URLError as err:
        raise BridgeError(f"Cannot reach Discratcher bridge at {url}: {err.reason}") from err


def discover_bridge_url() -> str:
    """Resolve the active Discratcher Local Bridge base URL."""
    env_url = os.environ.get("DISCRATCHER_BRIDGE_URL", "").strip().rstrip("/")
    if env_url:
        return env_url

    for path in _candidate_bridge_files():
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                info = json.load(fh)
            url = str(info.get("url") or "").strip().rstrip("/")
            if not url and isinstance(info.get("port"), int):
                url = f"http://127.0.0.1:{info['port']}"
            if url:
                try:
                    health = _http_json(f"{url}/health", timeout=1.0)
                    if isinstance(health, dict) and health.get("app") == "Discratcher":
                        return url
                except BridgeError:
                    pass
        except OSError:
            pass

    for port in DEFAULT_BRIDGE_PORTS:
        url = f"http://127.0.0.1:{port}"
        try:
            health = _http_json(f"{url}/health", timeout=0.6)
            if isinstance(health, dict) and health.get("app") == "Discratcher":
                return url
        except BridgeError:
            continue

    raise BridgeError(
        "Discratcher Local Bridge was not found. Start Discratcher desktop app first or set DISCRATCHER_BRIDGE_URL."
    )


class BridgeClient:
    """Thin HTTP REST wrapper over Discratcher's Local Bridge."""

    def __init__(self, base_url: str | None = None) -> None:
        self._explicit_url = base_url.rstrip("/") if base_url else None

    @property
    def base_url(self) -> str:
        if self._explicit_url:
            return self._explicit_url
        return discover_bridge_url()

    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> Any:
        return _http_json(f"{self.base_url}{path}", method=method, payload=payload, timeout=timeout)


def _prop_schema(kind: str, description: str, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"type": kind, "description": description}
    out.update(extra)
    return out


def _tool(
    name: str,
    description: str,
    properties: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties or {},
        "additionalProperties": True,
    }
    if required:
        schema["required"] = required
    return {"name": name, "description": description, "inputSchema": schema}


def mcp_tools_list() -> list[dict[str, Any]]:
    """Return the 32 MCP tools exposed by discratcher-mcp-plugin."""
    return [
        # ---- 22 Core Discratcher Design / Advisor / ISO / Burn tools ----
        _tool(
            "discratcher_status",
            "Inspect live Discratcher status: local bridge port, active scene summary, optical options, linked live keys, and installed external plugins.",
        ),
        _tool(
            "discratcher_get_scene",
            "Read the active HoloScene JSON from Discratcher desktop UI or load a saved design directory via designDir.",
            {"designDir": _prop_schema("string", "Optional saved design directory containing design.json.")},
        ),
        _tool(
            "discratcher_optical_advisor",
            "Evaluate holographic viewing geometry, diffraction usable zones, glare bands, eyeOffsetMm (phone-flash geometry), and parameter recommendations.",
            {
                "designDir": _prop_schema("string", "Optional saved design folder; defaults to active scene."),
                "presetId": _prop_schema("string", "Optional DVD calibration preset ID."),
                "discSizeCm": _prop_schema("integer", "Disc diameter (12 or 8 cm).", enum=[8, 12]),
                "lampMm": _prop_schema("array", "Lamp [x, y, z] in mm."),
                "distanceMm": _prop_schema("number", "Viewer distance in mm (150..600)."),
                "goal": _prop_schema("string", "Optimization goal (e.g. flash, depth, colour, animation)."),
                "viewCount": _prop_schema("integer", "Target view count for parallax/animation."),
                "frameCount": _prop_schema("integer", "Number of animation frames."),
            },
        ),
        _tool(
            "discratcher_render_preview",
            "Solve the active (or saved) scene with disc-core's physical diffraction solver and render a simulated disc preview PNG, returning luminance diagnostics and (by default) an MCP image content block.",
            {
                "designDir": _prop_schema("string", "Optional saved design folder; defaults to active scene."),
                "presetId": _prop_schema("string", "Optional DVD calibration preset ID."),
                "grid": _prop_schema("integer", "Solve grid resolution (64..512, default 256)."),
                "chromaWeight": _prop_schema("number", "Neutral/chroma weight."),
                "exposure": _prop_schema("number", "Target exposure scale."),
                "turnDeg": _prop_schema("number", "Disc rotation angle in degrees."),
                "tiltDeg": _prop_schema("number", "Disc viewing tilt angle in degrees."),
                "headXMm": _prop_schema("number", "Viewer lateral head offset X in mm."),
                "size": _prop_schema("integer", "Output PNG size in pixels (default 384)."),
                "groove": _prop_schema("number", "Simulated groove strength (default 0.35)."),
                "outputPngPath": _prop_schema("string", "Optional file path to save the rendered PNG."),
                "returnImage": _prop_schema("boolean", "Include base64 image/png block in MCP response (default true)."),
            },
        ),
        _tool(
            "discratcher_new_design",
            "Create a fresh holographic disc design in the active Discratcher UI window.",
            {
                "discSizeCm": _prop_schema("number", "Disc size in cm (12 or 8)."),
                "name": _prop_schema("string", "Optional draft design name."),
            },
        ),
        _tool(
            "discratcher_set_params",
            "Update global HoloScene / carving parameters in the live editor (lampMm, distanceMm, eyeOffsetMm, fiducial, chromaWeight, exposure, discSizeCm, volumeLabel, deadZoneCarriers, servoSafeDither, maxDarkDutyCycle, positionId, etc.).",
            {
                "discSizeCm": _prop_schema("number", "Disc diameter (12 or 8)."),
                "name": _prop_schema("string", "Design title."),
                "volumeLabel": _prop_schema("string", "ISO / Joliet volume label (up to 16 chars)."),
                "deadZoneCarriers": _prop_schema("boolean", "Enable experimental dead-zone colour carriers."),
                "lampMm": _prop_schema("array", "Lamp [x, y, z] in mm."),
                "distanceMm": _prop_schema("number", "Viewer distance in mm."),
                "eyeOffsetMm": _prop_schema("array", "Eye [x, y] offset in mm."),
                "fiducial": _prop_schema("boolean", "Add rim lamp azimuth fiducial."),
                "chromaWeight": _prop_schema("number", "Global chroma weight."),
                "exposure": _prop_schema("number", "Global colour exposure."),
                "servoSafeDither": _prop_schema("boolean", "Enable servo-safe duty dithering."),
                "maxDarkDutyCycle": _prop_schema("number", "Max dark duty cycle (0.50..0.85)."),
            },
        ),
        _tool(
            "discratcher_manage_position",
            "Add, update, remove, select, reorder, or duplicate viewing-angle positions in the active HoloScene.",
            {
                "action": _prop_schema("string", "Operation to perform.", enum=["add", "update", "remove", "select", "reorder", "duplicate"]),
                "id": _prop_schema("string", "Target position ID."),
                "name": _prop_schema("string", "Position display name."),
                "phiDeg": _prop_schema("number", "Position viewing azimuth (deg)."),
                "spin": _prop_schema("boolean", "Enable full 360-degree spin solving."),
                "neutral": _prop_schema("number", "Position neutral/chroma override."),
                "index": _prop_schema("integer", "Target index for reorder."),
            },
            ["action"],
        ),
        _tool(
            "discratcher_manage_crop",
            "Add, update, remove, clear, or reorder sector, circle, polygon, or image-mask crops on the target viewing position.",
            {
                "action": _prop_schema("string", "Crop action.", enum=["add", "update", "remove", "clear", "reorder"]),
                "positionId": _prop_schema("string", "Target position ID."),
                "id": _prop_schema("string", "Crop item ID."),
                "kind": _prop_schema("string", "Crop shape kind (sector, circle, polygon, mask)."),
                "mode": _prop_schema("string", "Boolean crop mode (add or subtract)."),
                "path": _prop_schema("string", "Mask image path when kind=mask."),
            },
            ["action"],
        ),
        _tool(
            "discratcher_import_model",
            "Stage and import a 3D mesh (.glb/.gltf/.obj) into Discratcher's active scene.",
            {
                "path": _prop_schema("string", "Path to .glb, .gltf, or .obj file."),
                "name": _prop_schema("string", "Display name."),
                "colour": _prop_schema("boolean", "Preserve model vertex/texture colours."),
                "mode": _prop_schema("string", "real or transform."),
                "tiltDeg": _prop_schema("number", "Tilt span for transform mode."),
                "positionMm": _prop_schema("array", "[x, y, z] position in mm."),
                "rotationDeg": _prop_schema("array", "[rx, ry, rz] rotation in degrees."),
                "scaleMm": _prop_schema("array", "[sx, sy, sz] scale in mm."),
                "sourceKey": _prop_schema("string", "Live-sync key to update existing item."),
                "liveUpdate": _prop_schema("boolean", "Replace matching sourceKey item in-place."),
                "focusWindow": _prop_schema("boolean", "Focus Discratcher window after import."),
            },
            ["path"],
        ),
        _tool(
            "discratcher_import_picture",
            "Stage and import a flat picture (PNG/JPG/WebP/BMP/TIFF) into Discratcher's active scene.",
            {
                "path": _prop_schema("string", "Path to image file."),
                "name": _prop_schema("string", "Display name."),
                "colour": _prop_schema("boolean", "Solve as full diffraction colour picture."),
                "exposure": _prop_schema("number", "Target brightness scale."),
                "colourSolver": _prop_schema("string", "enhanced or original."),
                "spin": _prop_schema("boolean", "Enable full 360-degree spin solving for colour pictures."),
                "deadZoneFill": _prop_schema("string", "background or spinFill."),
                "sourceKey": _prop_schema("string", "Live-sync key."),
                "liveUpdate": _prop_schema("boolean", "Update existing item matching sourceKey."),
                "focusWindow": _prop_schema("boolean", "Focus Discratcher window after import."),
            },
            ["path"],
        ),
        _tool(
            "discratcher_import_sequence",
            "Stage and import an animated frame sequence (explicit frames array or folder dir) into Discratcher.",
            {
                "frames": _prop_schema("array", "Explicit list of frame image paths."),
                "dir": _prop_schema("string", "Directory containing frame images (sorted naturally)."),
                "name": _prop_schema("string", "Sequence display name."),
                "colour": _prop_schema("boolean", "Solve sequence frames in colour."),
                "tiltDeg": _prop_schema("number", "Tilt span in degrees."),
                "exposure": _prop_schema("number", "Target brightness scale."),
                "multiplex": _prop_schema("string", "angle, radialStrips, hogelGrid, or sectors."),
                "hogelMode": _prop_schema("string", "Spatial Hogel mode for hogelGrid/radialStrips: uniform (full disc) or adaptive (diff regions only)."),
                "stripWidthMm": _prop_schema("number", "Strip/hogel cell width in mm."),
                "suppression": _prop_schema("number", "Off-angle dark suppression weight."),
                "spin": _prop_schema("boolean", "360-degree spin solving."),
                "deadZoneFill": _prop_schema("string", "background or spinFill."),
                "sourceKey": _prop_schema("string", "Live-sync key."),
                "liveUpdate": _prop_schema("boolean", "Update existing item matching sourceKey."),
                "focusWindow": _prop_schema("boolean", "Focus Discratcher window."),
            },
        ),
        _tool(
            "discratcher_update_item",
            "Patch properties of an existing model or picture/sequence item by id.",
            {
                "id": _prop_schema("string", "Target item ID."),
                "patch": _prop_schema("object", "Fields to patch (name, visible, colour, mode, tiltDeg, exposure, spin, colourSolver, deadZoneFill, multiplex, hogelMode, frames, etc.)."),
            },
            ["id", "patch"],
        ),
        _tool(
            "discratcher_reorder_item",
            "Move an item to another viewing position or index within its position list.",
            {
                "id": _prop_schema("string", "Item ID."),
                "positionId": _prop_schema("string", "Optional destination position ID."),
                "index": _prop_schema("integer", "Destination 0-based index."),
            },
            ["id"],
        ),
        _tool(
            "discratcher_remove_item",
            "Remove an item from the active HoloScene by id.",
            {"id": _prop_schema("string", "Item ID to remove.")},
            ["id"],
        ),
        _tool(
            "discratcher_set_lighting",
            "Set scene lighting and camera viewing parameters (lampMm, distanceMm, eyeOffsetMm, fiducial, chromaWeight, exposure).",
            {
                "lampMm": _prop_schema("array", "Lamp [x, y, z] in mm."),
                "distanceMm": _prop_schema("number", "Viewing distance in mm."),
                "eyeOffsetMm": _prop_schema("array", "Eye [x, y] offset in mm."),
                "fiducial": _prop_schema("boolean", "Write rim lamp azimuth fiducial."),
                "chromaWeight": _prop_schema("number", "Chroma balance weight."),
                "exposure": _prop_schema("number", "Exposure multiplier."),
            },
        ),
        _tool(
            "discratcher_save_design",
            "Save the active HoloScene design to its current design folder or a target dir.",
            {"dir": _prop_schema("string", "Optional target design directory path.")},
        ),
        _tool(
            "discratcher_open_design",
            "Open an existing saved design folder or design.json in Discratcher.",
            {"path": _prop_schema("string", "Path to design directory or design.json.")},
            ["path"],
        ),
        _tool(
            "discratcher_list_presets",
            "List calibrated DVD/CD disc geometry presets saved in Discratcher.",
        ),
        _tool(
            "discratcher_list_drives",
            "Probe connected optical drives and inserted disc media status.",
        ),
        _tool(
            "discratcher_export_iso",
            "Solve and export a buildable hologram ISO image to outputIsoPath without touching any optical drive.",
            {
                "outputIsoPath": _prop_schema("string", "Destination .iso file path."),
                "designDir": _prop_schema("string", "Optional saved design directory; defaults to active scene."),
                "presetId": _prop_schema("string", "Optional DVD preset ID."),
                "chromaWeight": _prop_schema("number", "Override chroma weight."),
                "exposure": _prop_schema("number", "Override exposure."),
                "grid": _prop_schema("integer", "Solve grid resolution (64..1024)."),
                "servoSafeDither": _prop_schema("boolean", "Enable servo-safe dithering (default true)."),
                "maxDarkDutyCycle": _prop_schema("number", "Max dark duty cycle (default 0.65)."),
            },
            ["outputIsoPath"],
        ),
        _tool(
            "discratcher_burn_status",
            "Poll status and live percentage progress of the asynchronous ISO compose / optical burn job.",
        ),
        _tool(
            "discratcher_burn_design",
            "Compose and burn the active or saved design to a blank/erasable DVD (requires confirmWrite: true), or pass cancel: true to abort an active burn.",
            {
                "confirmWrite": _prop_schema("boolean", "Must be true to write physical optical media."),
                "cancel": _prop_schema("boolean", "Set true to request cancellation of the active burn job."),
                "designDir": _prop_schema("string", "Optional saved design directory; defaults to active scene."),
                "driveId": _prop_schema("string", "Optional optical drive ID."),
                "presetId": _prop_schema("string", "Optional DVD calibration preset ID."),
                "speed": _prop_schema("integer", "Write speed (1..24, default 4)."),
                "verify": _prop_schema("boolean", "Verify disc sectors after write."),
                "autoCleanIso": _prop_schema("boolean", "Delete temporary ISO after burn finishes (default true)."),
            },
        ),
        # ---- 10 Schema v1 External Plugin Management tools ----
        _tool(
            "discratcher_list_plugins",
            "List all installed external Schema v1 plugins, including enabled state, host detection, addons, actions, and importers.",
            {"refreshStatus": _prop_schema("boolean", "If true, probe runtime status for every plugin.")},
        ),
        _tool(
            "discratcher_refresh_plugin_status",
            "Run the status action for a specific installed plugin and return updated PluginInfo.",
            {"id": _prop_schema("string", "Installed plugin ID.")},
            ["id"],
        ),
        _tool(
            "discratcher_install_plugin",
            "Install a Schema v1 external plugin from a GitHub repository (owner/repo or URL), a release .zip URL, or a local directory/.zip path.",
            {
                "source": _prop_schema("string", "GitHub owner/repo slug, GitHub URL, or .zip download URL."),
                "path": _prop_schema("string", "Local plugin directory or .zip archive path."),
            },
        ),
        _tool(
            "discratcher_update_plugin",
            "Update an installed plugin from its recorded origin source/repository.",
            {"id": _prop_schema("string", "Plugin ID to update.")},
            ["id"],
        ),
        _tool(
            "discratcher_remove_plugin",
            "Uninstall an external plugin by ID, optionally removing its deployed host add-on first.",
            {
                "id": _prop_schema("string", "Plugin ID to remove."),
                "uninstallHost": _prop_schema("boolean", "Run uninstallHostAddon before removing plugin files."),
            },
            ["id"],
        ),
        _tool(
            "discratcher_set_plugin_enabled",
            "Enable or disable an installed external plugin.",
            {
                "id": _prop_schema("string", "Plugin ID."),
                "enabled": _prop_schema("boolean", "Whether the plugin is enabled."),
            },
            ["id", "enabled"],
        ),
        _tool(
            "discratcher_set_plugin_host_path",
            "Set or reset (empty string) the host application executable or directory path for a plugin.",
            {
                "id": _prop_schema("string", "Plugin ID."),
                "path": _prop_schema("string", "Host application path, or empty string to reset to auto-detection."),
            },
            ["id", "path"],
        ),
        _tool(
            "discratcher_deploy_plugin_addon",
            "Install/update or uninstall the plugin's add-on inside its host application (e.g. Blender add-on or CharaStudio BepInEx plugin).",
            {
                "id": _prop_schema("string", "Plugin ID."),
                "action": _prop_schema("string", "Deployment action.", enum=["install", "uninstall"]),
            },
            ["id", "action"],
        ),
        _tool(
            "discratcher_launch_plugin",
            "Run a plugin launch target (actions.launch) or custom action (actions.custom) by ID.",
            {
                "id": _prop_schema("string", "Plugin ID."),
                "target": _prop_schema("string", "Launch target ID (for actions.launch)."),
                "actionId": _prop_schema("string", "Custom action ID (for actions.custom)."),
                "kind": _prop_schema("string", "Explicit action kind: 'launch' (default) or 'custom'.", enum=["launch", "custom"]),
            },
            ["id"],
        ),
        _tool(
            "discratcher_import_plugin_file",
            "List registered plugin file importers (when filePath is omitted) or import a third-party project file (e.g. .blend) via an enabled Schema v1 plugin importer.",
            {
                "filePath": _prop_schema("string", "Path to input file to convert/import; omit to list registered importers."),
                "options": _prop_schema("object", "Optional importer-specific JSON options passed via DISCRATCHER_IMPORT_OPTIONS_JSON."),
            },
        ),
    ]


def mcp_resources_list() -> list[dict[str, Any]]:
    return [
        {
            "uri": "discratcher://status",
            "name": "Discratcher Live Status",
            "description": "Local bridge port, active scene item counts, linked keys, and installed plugins.",
            "mimeType": "application/json",
        },
        {
            "uri": "discratcher://scene",
            "name": "Active HoloScene",
            "description": "Live HoloScene JSON and active solver options.",
            "mimeType": "application/json",
        },
        {
            "uri": "discratcher://presets",
            "name": "Disc Calibration Presets",
            "description": "Saved optical disc calibration geometry presets.",
            "mimeType": "application/json",
        },
        {
            "uri": "discratcher://parameters",
            "name": "Optical Parameter Reference",
            "description": "Valid ranges and defaults for lamp geometry, phone flash geometry, colour solvers, sequence multiplexing, and servo-safe burn flags.",
            "mimeType": "application/json",
        },
        {
            "uri": "discratcher://plugins",
            "name": "Installed External Plugins",
            "description": "Live inventory of Schema v1 plugins, statuses, actions, and file importers.",
            "mimeType": "application/json",
        },
    ]


PARAMETERS_DOC = {
    "discSizeCm": [12, 8],
    "lampPresets": {
        "held": [0.0, 260.0, 260.0],
        "overhead": [0.0, 150.0, 400.0],
        "flash": {"lampMm": [0.0, 200.0, 350.0], "eyeOffsetMm": [0.0, 70.0], "distanceMm": 350.0},
    },
    "sequenceMultiplex": ["angle", "radialStrips", "hogelGrid", "sectors"],
    "hogelMode": ["uniform", "adaptive"],
    "colourSolver": ["enhanced", "original"],
    "deadZoneFill": ["background", "spinFill"],
    "deadZoneCarriers": "boolean (experimental Scene option enabling dead-zone colour carriers)",
    "burnSafety": {
        "servoSafeDither": {"type": "boolean", "default": True},
        "maxDarkDutyCycle": {"type": "number", "range": [0.5, 0.85], "default": 0.65},
    },
}


class DiscratcherMcpServer:
    """Stateless JSON-RPC 2.0 dispatcher translating MCP calls to Discratcher Local Bridge REST requests."""

    def __init__(self, client: BridgeClient | None = None) -> None:
        self.client = client or BridgeClient()

    def read_resource(self, uri: str) -> list[dict[str, Any]]:
        if uri == "discratcher://status":
            data = self.client.request("GET", "/status")
        elif uri == "discratcher://scene":
            data = self.client.request("GET", "/scene")
        elif uri == "discratcher://presets":
            data = self.client.request("GET", "/presets")
        elif uri == "discratcher://plugins":
            data = self.client.request("GET", "/plugins")
        elif uri == "discratcher://parameters":
            data = PARAMETERS_DOC
        else:
            raise BridgeError(f"Unknown resource URI: {uri}")
        return [
            {
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(data, ensure_ascii=False, indent=2),
            }
        ]

    def call_tool(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        if name == "discratcher_status":
            return self._json_content(self.client.request("GET", "/status"))
        if name == "discratcher_get_scene":
            design_dir = args.get("designDir")
            data = (
                self.client.request("POST", "/scene", {"designDir": design_dir})
                if design_dir
                else self.client.request("GET", "/scene")
            )
            return self._json_content(data)
        if name == "discratcher_optical_advisor":
            return self._json_content(self.client.request("POST", "/advisor", args))
        if name == "discratcher_render_preview":
            res = self.client.request("POST", "/render-preview", args)
            if isinstance(res, dict) and "pngBase64" in res:
                b64 = res.pop("pngBase64")
                blocks = [
                    {"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)},
                ]
                if b64:
                    blocks.append({"type": "image", "data": b64, "mimeType": "image/png"})
                return blocks
            return self._json_content(res)
        if name in (
            "discratcher_new_design",
            "discratcher_set_params",
            "discratcher_manage_position",
            "discratcher_manage_crop",
            "discratcher_update_item",
            "discratcher_reorder_item",
            "discratcher_remove_item",
            "discratcher_set_lighting",
            "discratcher_save_design",
            "discratcher_open_design",
        ):
            op = name.removeprefix("discratcher_")
            payload = dict(args)
            payload["op"] = op
            return self._json_content(self.client.request("POST", "/scene/command", payload))
        if name == "discratcher_import_model":
            return self._json_content(self.client.request("POST", "/import/model", args))
        if name == "discratcher_import_picture":
            return self._json_content(self.client.request("POST", "/import/picture", args))
        if name == "discratcher_import_sequence":
            return self._json_content(self.client.request("POST", "/import/sequence", args))
        if name == "discratcher_list_presets":
            return self._json_content(self.client.request("GET", "/presets"))
        if name == "discratcher_list_drives":
            return self._json_content(self.client.request("GET", "/drives"))
        if name == "discratcher_export_iso":
            return self._json_content(self.client.request("POST", "/export-iso", args, timeout=600.0))
        if name == "discratcher_burn_status":
            return self._json_content(self.client.request("GET", "/burn/status"))
        if name == "discratcher_burn_design":
            if args.get("cancel") is True:
                return self._json_content(self.client.request("POST", "/burn/cancel", {}))
            return self._json_content(self.client.request("POST", "/burn/start", args))

        # Plugin management tools
        if name == "discratcher_list_plugins":
            plugins = self.client.request("GET", "/plugins")
            if args.get("refreshStatus") and isinstance(plugins, list):
                refreshed = []
                for p in plugins:
                    pid = (p.get("manifest") or {}).get("id")
                    if pid:
                        refreshed.append(self.client.request("POST", "/plugins/refresh", {"id": pid}))
                plugins = refreshed
            return self._json_content(plugins)
        if name == "discratcher_refresh_plugin_status":
            return self._json_content(self.client.request("POST", "/plugins/refresh", {"id": args["id"]}))
        if name == "discratcher_install_plugin":
            return self._json_content(self.client.request("POST", "/plugins/install", args, timeout=180.0))
        if name == "discratcher_update_plugin":
            return self._json_content(self.client.request("POST", "/plugins/update", {"id": args["id"]}, timeout=180.0))
        if name == "discratcher_remove_plugin":
            return self._json_content(self.client.request("POST", "/plugins/remove", args))
        if name == "discratcher_set_plugin_enabled":
            return self._json_content(self.client.request("POST", "/plugins/enable", args))
        if name == "discratcher_set_plugin_host_path":
            return self._json_content(self.client.request("POST", "/plugins/host-path", args))
        if name == "discratcher_deploy_plugin_addon":
            action = args.get("action")
            route = "/plugins/install-addon" if action == "install" else "/plugins/uninstall-addon"
            if action not in ("install", "uninstall"):
                raise BridgeError(f"Invalid deploy action '{action}': expected 'install' or 'uninstall'")
            return self._json_content(self.client.request("POST", route, {"id": args["id"]}, timeout=180.0))
        if name == "discratcher_launch_plugin":
            kind = args.get("kind") or ("custom" if args.get("actionId") else "launch")
            if kind == "custom":
                action_id = args.get("actionId") or args.get("target")
                if not action_id:
                    raise BridgeError("Missing required 'actionId' for kind='custom'")
                return self._json_content(
                    self.client.request("POST", "/plugins/action", {"id": args["id"], "actionId": action_id})
                )
            target = args.get("target") or "default"
            return self._json_content(
                self.client.request("POST", "/plugins/launch", {"id": args["id"], "target": target})
            )
        if name == "discratcher_import_plugin_file":
            if not args.get("filePath"):
                return self._json_content(self.client.request("GET", "/plugins/importers"))
            return self._json_content(self.client.request("POST", "/plugins/import-file", args, timeout=300.0))

        raise KeyError(name)

    @staticmethod
    def _json_content(value: Any) -> list[dict[str, Any]]:
        return [{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=2)}]

    def handle_rpc(self, req: Any) -> dict[str, Any] | None:
        """Process one JSON-RPC 2.0 object. Returns None for notifications."""
        if not isinstance(req, dict):
            return self._error(None, -32600, "Invalid Request: expected JSON object")
        req_id = req.get("id")
        method = req.get("method")
        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method")

        if req_id is None or method.startswith("notifications/"):
            return None

        params = req.get("params") or {}
        if method == "initialize":
            return self._ok(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )
        if method == "ping":
            return self._ok(req_id, {})
        if method == "tools/list":
            return self._ok(req_id, {"tools": mcp_tools_list()})
        if method == "resources/list":
            return self._ok(req_id, {"resources": mcp_resources_list()})
        if method == "resources/read":
            uri = params.get("uri") if isinstance(params, dict) else None
            if not isinstance(uri, str) or not uri:
                return self._error(req_id, -32602, "Missing required params.uri")
            try:
                contents = self.read_resource(uri)
                return self._ok(req_id, {"contents": contents})
            except Exception as exc:
                return self._error(req_id, -32000, str(exc))
        if method == "tools/call":
            if not isinstance(params, dict) or not isinstance(params.get("name"), str):
                return self._error(req_id, -32602, "Missing required params.name")
            name = params["name"]
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                return self._error(req_id, -32602, "params.arguments must be an object")
            known = {t["name"] for t in mcp_tools_list()}
            if name not in known:
                return self._error(req_id, -32602, f"Unknown tool: {name}")
            try:
                content = self.call_tool(name, args)
                return self._ok(req_id, {"content": content, "isError": False})
            except Exception as exc:
                return self._ok(
                    req_id,
                    {"content": [{"type": "text", "text": str(exc)}], "isError": True},
                )
        return self._error(req_id, -32601, f"Method not found: {method}")

    @staticmethod
    def _ok(req_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def run_stdio(server: DiscratcherMcpServer) -> None:
    """Serve newline-delimited JSON-RPC 2.0 over stdin/stdout."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = DiscratcherMcpServer._error(None, -32700, f"Parse error: {exc}")
        else:
            resp = server.handle_rpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def make_http_handler(server: DiscratcherMcpServer) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/health":
                bridge_ok = False
                bridge_url = None
                try:
                    bridge_url = server.client.base_url
                    bridge_ok = True
                except BridgeError:
                    pass
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "server": SERVER_NAME,
                        "version": SERVER_VERSION,
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "bridgeConnected": bridge_ok,
                        "bridgeUrl": bridge_url,
                    },
                )
                return
            if path == "/mcp":
                self._send_json(
                    200,
                    {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION,
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "transport": "streamable-http",
                    },
                )
                return
            self._send_json(404, {"error": f"Unknown endpoint GET {path}"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path != "/mcp":
                self._send_json(404, {"error": f"Unknown endpoint POST {path}"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, DiscratcherMcpServer._error(None, -32700, "Invalid Content-Length"))
                return
            raw = self.rfile.read(max(0, length))
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                self._send_json(200, DiscratcherMcpServer._error(None, -32700, f"Parse error: {exc}"))
                return
            resp = server.handle_rpc(req)
            if resp is None:
                self.send_response(HTTPStatus.ACCEPTED)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(200, resp)

    return Handler


def run_http(server: DiscratcherMcpServer, host: str, port: int) -> None:
    httpd = ThreadingHTTPServer((host, port), make_http_handler(server))
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discratcher standalone MCP server")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stdio", action="store_true", help="Serve JSON-RPC 2.0 over stdin/stdout (default)")
    mode.add_argument("--http", action="store_true", help="Serve Streamable HTTP (/mcp)")
    parser.add_argument("--host", default=DEFAULT_HTTP_HOST, help="HTTP bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_HTTP_PORT, help="HTTP listen port (default 47831)")
    parser.add_argument("--bridge-url", default=None, help="Explicit Discratcher Local Bridge URL")
    args = parser.parse_args(argv)

    server = DiscratcherMcpServer(BridgeClient(args.bridge_url))
    if args.http:
        run_http(server, args.host, args.port)
    else:
        run_stdio(server)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
