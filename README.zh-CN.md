# discratcher-mcp-plugin

<p align="center">
  <a href="README.md">English</a> | 简体中文 | <a href="README.zh-TW.md">正體中文</a>
</p>

[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3-9045f9.svg)](./LICENSE)

面向 **[Discratcher](https://github.com/whoiswei114514/Discratcher)**（[上游仓库](https://github.com/POPCORNBOOM/Discratcher)）的独立 [Schema v1](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.zh-CN.md) **Model Context Protocol (MCP)** 服务端插件，支持 Windows、macOS 与 Linux。

将 MCP（`stdio` 与 `Streamable HTTP`）从 Discratcher 核心解耦为独立插件，让 AI 助手（Claude Desktop、Cursor、Antigravity、Codex 等）能够：
- 读取实时全息场景、盘片标定预设、光驱状态，并调用光学物理诊断（`discratcher_optical_advisor`）
- 渲染仿真衍射预览图（`discratcher_render_preview`，直接返回 `image/png`）
- 编辑观测组位置、裁切、3D 模型、静态图片以及多帧序列（并自动合并已启用插件声明的参数扩展）
- 导出全息 ISO 镜像并刻录已标定的 DVD（`discratcher_export_iso`、`discratcher_burn_design`）
- **零合并动态发现插件自声明的 MCP 工具、参数与资源**：依据 Schema v1 规范自动从已启用插件的 `uiPanels` 与 `mcp` 清单合成扩展，新增插件无需修改本仓库
- **通过 MCP 直接安装、更新、启用、配置、部署宿主扩展、启动并调用其他 Schema v1 外部插件**（`discratcher_install_plugin`、`discratcher_deploy_plugin_addon`、`discratcher_launch_plugin` 等）

---

## 快速开始

1. 在 Discratcher 的 **设置 → 插件（Settings → Plugins）** 中输入以下仓库并安装：
   ```text
   whoiswei114514/discratcher-mcp-plugin
   ```
2. 点击 **复制 stdio MCP 配置（Copy stdio MCP Config）** 获取可直接粘贴到 AI 客户端的 `mcpServers.discratcher` JSON 配置；或点击 **背景启动 MCP HTTP（Start MCP HTTP Daemon）** 在 `http://127.0.0.1:47831/mcp` 监听服务（亦提供 **复制 HTTP MCP 配置** 与 **停止 MCP HTTP** 按钮）。

### 命令行用法

```bash
# stdio 传输模式（通过 bridge.json 自动发现 Discratcher 本地桥接端口）
python3 mcp_server.py --stdio

# Streamable HTTP 传输模式
python3 mcp_server.py --http --host 127.0.0.1 --port 47831
```

## 工具（32 项核心 + 动态插件工具）与资源（5 项核心 + 动态）

- **场景与光学物理（22 项核心）**：`discratcher_status`、`discratcher_get_scene`、`discratcher_optical_advisor`、`discratcher_render_preview`、`discratcher_new_design`、`discratcher_set_params`、`discratcher_manage_position`、`discratcher_manage_crop`、`discratcher_import_model`、`discratcher_import_picture`、`discratcher_import_sequence`、`discratcher_update_item`、`discratcher_reorder_item`、`discratcher_remove_item`、`discratcher_set_lighting`、`discratcher_save_design`、`discratcher_open_design`、`discratcher_list_presets`、`discratcher_list_drives`、`discratcher_export_iso`、`discratcher_burn_status`、`discratcher_burn_design`。
- **插件管理（10 项核心）**：`discratcher_list_plugins`、`discratcher_refresh_plugin_status`、`discratcher_install_plugin`、`discratcher_update_plugin`、`discratcher_remove_plugin`、`discratcher_set_plugin_enabled`、`discratcher_set_plugin_host_path`、`discratcher_deploy_plugin_addon`、`discratcher_launch_plugin`、`discratcher_import_plugin_file`。
- **MCP 资源（5 项核心）**：`discratcher://status`、`discratcher://scene`、`discratcher://presets`、`discratcher://parameters`（实时合并已启用插件参数）、`discratcher://plugins`。
- **插件自声明 MCP 规范**：外部插件直接在 `discratcher-plugin.json` 中声明 `mcp`（工具、参数扩展、资源与安全分发策略），统一规范见 [Discratcher 外部插件规范（PLUGIN_SPEC.zh-CN.md）](https://github.com/whoiswei114514/Discratcher/blob/main/docs/PLUGIN_SPEC.zh-CN.md)。

## 开源许可

`GPL-3.0-or-later` — 详见 [LICENSE](./LICENSE)。
