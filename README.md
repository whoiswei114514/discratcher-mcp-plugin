# discratcher-mcp-plugin

<p align="center">
  English | <a href="README.zh-CN.md">简体中文</a> | <a href="README.zh-TW.md">正體中文</a>
</p>

[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3-9045f9.svg)](./LICENSE)

Standalone [Schema v1](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.md) **Model Context Protocol (MCP)** server plugin for **[Discratcher](https://github.com/whoiswei114514/Discratcher)** ([Upstream](https://github.com/POPCORNBOOM/Discratcher)), supporting Windows, macOS, and Linux.

Decouples MCP (`stdio` + `Streamable HTTP`) out of Discratcher core so AI assistants (Claude Desktop, Cursor, Antigravity, Codex, etc.) can:
- Inspect live optical scenes, calibration presets, optical drives, and physics diagnostics (`discratcher_optical_advisor`)
- Render simulated diffraction previews (`discratcher_render_preview` returning `image/png`)
- Edit positions, crops, 3D models, flat pictures, and multi-frame sequences (plus any plugin-declared extension parameters)
- Export hologram ISOs and burn calibrated DVDs (`discratcher_export_iso`, `discratcher_burn_design`)
- **Zero-merge dynamic discovery of plugin-declared MCP tools, parameter extensions, and resources** from any enabled Schema v1 plugin (`uiPanels` auto-derivation + explicit `mcp` manifest declarations)
- **Install, update, enable, configure, deploy host add-ons, launch, and run importers for external Schema v1 plugins** right from MCP (`discratcher_install_plugin`, `discratcher_deploy_plugin_addon`, `discratcher_launch_plugin`, etc.)

---

## Quickstart

1. In Discratcher **Settings → Plugins**, install from GitHub:
   ```text
   whoiswei114514/discratcher-mcp-plugin
   ```
2. Click **Copy stdio MCP Config** to copy a ready-to-paste `mcpServers.discratcher` JSON snippet for your AI client, or click **Start MCP HTTP Daemon** (or **Launch MCP HTTP**) to listen on `http://127.0.0.1:47831/mcp` (**Copy HTTP MCP Config** / **Stop MCP HTTP Daemon** are also provided).

### CLI Usage

```bash
# stdio transport (auto-discovers Discratcher Local Bridge via bridge.json)
python3 mcp_server.py --stdio

# Streamable HTTP transport
python3 mcp_server.py --http --host 127.0.0.1 --port 47831
```

## Tools (32 Core + Dynamic Plugin Tools) & Resources (5 Core + Dynamic)

- **Scene & Physics (22 Core)**: `discratcher_status`, `discratcher_get_scene`, `discratcher_optical_advisor`, `discratcher_render_preview`, `discratcher_new_design`, `discratcher_set_params`, `discratcher_manage_position`, `discratcher_manage_crop`, `discratcher_import_model`, `discratcher_import_picture`, `discratcher_import_sequence`, `discratcher_update_item`, `discratcher_reorder_item`, `discratcher_remove_item`, `discratcher_set_lighting`, `discratcher_save_design`, `discratcher_open_design`, `discratcher_list_presets`, `discratcher_list_drives`, `discratcher_export_iso`, `discratcher_burn_status`, `discratcher_burn_design`.
- **Plugin Management (10 Core)**: `discratcher_list_plugins`, `discratcher_refresh_plugin_status`, `discratcher_install_plugin`, `discratcher_update_plugin`, `discratcher_remove_plugin`, `discratcher_set_plugin_enabled`, `discratcher_set_plugin_host_path`, `discratcher_deploy_plugin_addon`, `discratcher_launch_plugin`, `discratcher_import_plugin_file`.
- **Resources (5 Core)**: `discratcher://status`, `discratcher://scene`, `discratcher://presets`, `discratcher://parameters` (live-merged with plugin extensions), `discratcher://plugins`.
- **Plugin Self-Declared MCP Support**: External plugins declare their own MCP parameters, custom tools (`pluginAction`, `pluginLaunch`, `fileImport`, `sceneCommand`, allowlisted `bridgeHttp`), and `discratcher://plugin/<id>/...` resources directly inside `discratcher-plugin.json`. See the canonical [Discratcher Plugin Specification](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.md#d-mcp-declarative-mcp-support--zero-merge-extension-contract).

## License

`GPL-3.0-or-later` — see [LICENSE](./LICENSE).
