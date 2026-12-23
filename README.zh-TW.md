# discratcher-mcp-plugin

<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | 正體中文
</p>

[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3-9045f9.svg)](./LICENSE)

面向 **[Discratcher](https://github.com/whoiswei114514/Discratcher)**（[上游專案](https://github.com/POPCORNBOOM/Discratcher)）的獨立 [Schema v1](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.zh-CN.md) **Model Context Protocol (MCP)** 伺服端外掛，支援 Windows、macOS 與 Linux。

將 MCP（`stdio` 與 `Streamable HTTP`）從 Discratcher 核心解耦為獨立外掛，讓 AI 助理（Claude Desktop、Cursor、Antigravity、Codex 等）得以：
- 檢視即時全像場景、光碟標定預設、光碟機狀態，並執行光學物理診斷（`discratcher_optical_advisor`）
- 算圖模擬繞射預覽圖（`discratcher_render_preview`，直接回傳 `image/png`）
- 編輯觀測組位置、裁切、3D 模型、靜態圖片及多影格序列（並自動合併已啟用外掛聲明的參數擴充）
- 匯出全像 ISO 映像檔並刻錄已標定的 DVD（`discratcher_export_iso`、`discratcher_burn_design`）
- **零合併動態發現外掛自聲明的 MCP 工具、參數與資源**：依據 Schema v1 規範自動從已啟用外掛的 `uiPanels` 與 `mcp` 清單合成擴充，新增外掛無需修改本倉庫
- **透過 MCP 直接安裝、更新、啟用、設定、部署宿主擴充、啟動並呼叫其他 Schema v1 外部外掛**（`discratcher_install_plugin`、`discratcher_deploy_plugin_addon`、`discratcher_launch_plugin` 等）

---

## 快速開始

1. 於 Discratcher 的 **設定 → 外掛（Settings → Plugins）** 中填入以下倉庫安裝：
   ```text
   whoiswei114514/discratcher-mcp-plugin
   ```
2. 點擊 **複製 stdio MCP 設定（Copy stdio MCP Config）** 即可複製可貼入 AI 用戶端的 `mcpServers.discratcher` JSON 設定；或點擊 **背景啟動 MCP HTTP（Start MCP HTTP Daemon）** 於 `http://127.0.0.1:47831/mcp` 監聽服務（亦提供 **複製 HTTP MCP 設定** 與 **停止 MCP HTTP** 按鈕）。

### 命令列用法

```bash
# stdio 傳輸模式（透過 bridge.json 自動探測 Discratcher 本機橋接連接埠）
python3 mcp_server.py --stdio

# Streamable HTTP 傳輸模式
python3 mcp_server.py --http --host 127.0.0.1 --port 47831
```

## 工具（32 項核心 + 動態外掛工具）與資源（5 項核心 + 動態）

- **場景與光學物理（22 項核心）**：`discratcher_status`、`discratcher_get_scene`、`discratcher_optical_advisor`、`discratcher_render_preview`、`discratcher_new_design`、`discratcher_set_params`、`discratcher_manage_position`、`discratcher_manage_crop`、`discratcher_import_model`、`discratcher_import_picture`、`discratcher_import_sequence`、`discratcher_update_item`、`discratcher_reorder_item`、`discratcher_remove_item`、`discratcher_set_lighting`、`discratcher_save_design`、`discratcher_open_design`、`discratcher_list_presets`、`discratcher_list_drives`、`discratcher_export_iso`、`discratcher_burn_status`、`discratcher_burn_design`。
- **外掛管理（10 項核心）**：`discratcher_list_plugins`、`discratcher_refresh_plugin_status`、`discratcher_install_plugin`、`discratcher_update_plugin`、`discratcher_remove_plugin`、`discratcher_set_plugin_enabled`、`discratcher_set_plugin_host_path`、`discratcher_deploy_plugin_addon`、`discratcher_launch_plugin`、`discratcher_import_plugin_file`。
- **MCP 資源（5 項核心）**：`discratcher://status`、`discratcher://scene`、`discratcher://presets`、`discratcher://parameters`（即時合併已啟用外掛參數）、`discratcher://plugins`。
- **外掛自聲明 MCP 規範**：外部外掛直接在 `discratcher-plugin.json` 中聲明 `mcp`（工具、參數擴充、資源與安全分發策略），統一規範詳見 [Discratcher 外部外掛規範（PLUGIN_SPEC.zh-CN.md）](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.zh-CN.md)。

## 開源授權

`GPL-3.0-or-later` — 詳見 [LICENSE](./LICENSE)。
