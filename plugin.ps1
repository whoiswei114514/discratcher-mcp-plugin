# SPDX-License-Identifier: LicenseRef-GPLv3-NC-1.0
param(
    [string]$Action = "status"
)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = "Stop"

$PluginDir = if ($env:DISCRATCHER_PLUGIN_DIR) { $env:DISCRATCHER_PLUGIN_DIR } else { $PSScriptRoot }
$CacheDir = if ($env:DISCRATCHER_CACHE_DIR) { $env:DISCRATCHER_CACHE_DIR } else { Join-Path ([System.IO.Path]::GetTempPath()) "discratcher-mcp-plugin" }
New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

$PidFile = Join-Path $CacheDir "mcp-http.pid"
$LogFile = Join-Path $CacheDir "mcp-http.log"
$ServerScript = Join-Path $PluginDir "mcp_server.py"
$HttpPort = 47831
$HttpUrl = "http://127.0.0.1:$HttpPort/mcp"

function Write-JsonOut([hashtable]$Data) {
    $json = $Data | ConvertTo-Json -Depth 8 -Compress
    [Console]::Out.WriteLine($json)
}

function Find-Python {
    foreach ($candidate in @("python3.exe", "python.exe", "py.exe")) {
        foreach ($dir in ($env:PATH -split ';')) {
            if ([string]::IsNullOrWhiteSpace($dir)) { continue }
            $cand = Join-Path $dir.Trim('"') $candidate
            if (Test-Path -LiteralPath $cand -PathType Leaf) {
                return $cand
            }
        }
    }
    return $null
}

function Get-HttpDaemonPid {
    if (-not (Test-Path $PidFile)) {
        return $null
    }
    $raw = (Get-Content -Path $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($raw -match '^\d+$') {
        $pidVal = [int]$raw
        $proc = Get-Process -Id $pidVal -ErrorAction SilentlyContinue
        if ($proc) {
            return $pidVal
        }
    }
    Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
    return $null
}

function Test-HttpHealth {
    $tcp = $null
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $iar = $tcp.BeginConnect("127.0.0.1", $HttpPort, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne(120, $false)) { return $false }
        $tcp.EndConnect($iar)
    } catch {
        return $false
    } finally {
        if ($tcp) { $tcp.Dispose() }
    }
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$HttpPort/health" -TimeoutSec 1
        return [bool]($resp.ok)
    } catch {
        return $false
    }
}

$py = Find-Python

switch ($Action) {
    "status" {
        $pidVal = Get-HttpDaemonPid
        $httpUp = ($null -ne $pidVal) -or (Test-HttpHealth)
        $detail = if (-not $py) {
            "Python 3 was not found in PATH"
        } elseif ($httpUp) {
            "Python ready; HTTP MCP listening at $HttpUrl"
        } else {
            "Python ready for stdio MCP (HTTP daemon stopped)"
        }
        $detailZh = if (-not $py) {
            "系統 PATH 中未找到 Python 3"
        } elseif ($httpUp) {
            "Python 已就緒；HTTP MCP 運行於 $HttpUrl"
        } else {
            "stdio MCP 已就緒（HTTP 背景服務未啟動）"
        }
        Write-JsonOut @{
            ok = [bool]($null -ne $py)
            hostDetected = [bool]($null -ne $py)
            hostPath = if ($py) { $py } else { "" }
            addonInstalled = [bool](Test-Path $ServerScript)
            launchTargets = @("http-server")
            detail = $detail
            detailZh = $detailZh
        }
    }
    { $_ -in @("launch", "start-http") } {
        if (-not $py) {
            Write-JsonOut @{ ok = $false; error = "Python 3 not found in PATH" }
            exit 1
        }
        if ((Get-HttpDaemonPid) -or (Test-HttpHealth)) {
            Write-JsonOut @{
                ok = $true
                url = $HttpUrl
                message = "MCP HTTP server already running at $HttpUrl"
                messageZh = "MCP HTTP 服務已運行於 $HttpUrl"
            }
            exit 0
        }
        $argsList = @("`"$ServerScript`"", "--http", "--host", "127.0.0.1", "--port", "$HttpPort")
        $proc = Start-Process -FilePath $py -ArgumentList $argsList -WindowStyle Hidden -PassThru -RedirectStandardError $LogFile
        Set-Content -Path $PidFile -Value $proc.Id -Encoding ascii
        Start-Sleep -Milliseconds 350
        Write-JsonOut @{
            ok = $true
            pid = $proc.Id
            url = $HttpUrl
            message = "Started MCP HTTP server at $HttpUrl"
            messageZh = "已啟動 MCP HTTP 服務：$HttpUrl"
        }
    }
    "stop-http" {
        $pidVal = Get-HttpDaemonPid
        if ($pidVal) {
            Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
            Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
            Write-JsonOut @{
                ok = $true
                message = "Stopped MCP HTTP server"
                messageZh = "已停止 MCP HTTP 服務"
            }
        } else {
            Write-JsonOut @{
                ok = $true
                message = "MCP HTTP server is not running"
                messageZh = "MCP HTTP 服務目前未啟動"
            }
        }
    }
    "copy-stdio-config" {
        $pyCmd = if ($py) { $py } else { "python3" }
        $snippetObj = @{
            mcpServers = @{
                discratcher = @{
                    command = $pyCmd
                    args = @($ServerScript, "--stdio")
                }
            }
        }
        $snippet = $snippetObj | ConvertTo-Json -Depth 6
        Write-JsonOut @{
            ok = $true
            copyText = $snippet
            message = "Copied stdio MCP configuration to clipboard"
            messageZh = "已複製 stdio MCP 設定 JSON 到剪貼簿"
        }
    }
    "copy-http-config" {
        $snippetObj = @{
            mcpServers = @{
                discratcher = @{
                    url = $HttpUrl
                }
            }
        }
        $snippet = $snippetObj | ConvertTo-Json -Depth 6
        Write-JsonOut @{
            ok = $true
            copyText = $snippet
            message = "Copied HTTP MCP configuration ($HttpUrl) to clipboard"
            messageZh = "已複製 HTTP MCP 設定（$HttpUrl）到剪貼簿"
        }
    }
    default {
        Write-JsonOut @{ ok = $false; error = "Unknown action: $Action" }
        exit 1
    }
}
