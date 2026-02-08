<#
.SYNOPSIS
    Start the MCQ Maker MCP server with a Cloudflare tunnel.
.DESCRIPTION
    Launches the MCP server on port 8000 and a Cloudflare quick tunnel,
    then monitors the tunnel and restarts it if it drops.
    Press Ctrl+C to stop everything.
#>

$ErrorActionPreference = "Stop"
$PORT = 8000
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path

# Ensure cloudflared is on PATH
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("Path", "User")

# Kill anything on our port
$existing = Get-NetTCPConnection -LocalPort $PORT -ErrorAction SilentlyContinue |
    Select-Object -First 1 -ExpandProperty OwningProcess
if ($existing) {
    Write-Host "[*] Killing existing process on port $PORT (PID $existing)" -ForegroundColor Yellow
    Stop-Process -Id $existing -Force
    Start-Sleep -Seconds 1
}

# Start the MCP server
Write-Host "[*] Starting MCP server on port $PORT..." -ForegroundColor Cyan
$serverProc = Start-Process -FilePath "python" `
    -ArgumentList "server.py", "--transport", "streamable-http", "--host", "0.0.0.0", "--no-host-check" `
    -WorkingDirectory $SCRIPT_DIR `
    -PassThru -NoNewWindow `
    -RedirectStandardError "$SCRIPT_DIR\server.log"

# Wait for server to bind to port
$retries = 0
$listening = $false
while ($retries -lt 10) {
    Start-Sleep -Seconds 1
    $retries++
    $listening = Get-NetTCPConnection -LocalPort $PORT -ErrorAction SilentlyContinue
    if ($listening) { break }
}
if (-not $listening) {
    Write-Host "[!] Server failed to start after ${retries}s. Check server.log" -ForegroundColor Red
    exit 1
}
Write-Host "[+] MCP server running (PID $($serverProc.Id))" -ForegroundColor Green

# Function to start a new tunnel
function Start-Tunnel {
    Write-Host "[*] Starting Cloudflare tunnel..." -ForegroundColor Cyan
    # Clear old logs
    "" | Set-Content "$SCRIPT_DIR\tunnel.log" -ErrorAction SilentlyContinue
    "" | Set-Content "$SCRIPT_DIR\tunnel_out.log" -ErrorAction SilentlyContinue
    $tunnelProc = Start-Process -FilePath "cloudflared" `
        -ArgumentList "tunnel", "--url", "http://localhost:$PORT", "--no-autoupdate" `
        -PassThru -NoNewWindow `
        -RedirectStandardError "$SCRIPT_DIR\tunnel.log" `
        -RedirectStandardOutput "$SCRIPT_DIR\tunnel_out.log"

    Start-Sleep -Seconds 12

    # Extract the tunnel URL from the log (retry a few times)
    $url = $null
    for ($i = 0; $i -lt 5; $i++) {
        $log = Get-Content "$SCRIPT_DIR\tunnel.log" -Raw -ErrorAction SilentlyContinue
        if ($log -match "(https://[a-z0-9-]+\.trycloudflare\.com)") {
            $url = $Matches[1]
            break
        }
        Start-Sleep -Seconds 2
    }

    if ($url) {
        Write-Host ""
        Write-Host "============================================" -ForegroundColor Green
        Write-Host "  TUNNEL URL: $url" -ForegroundColor White -BackgroundColor DarkGreen
        Write-Host "  MCP URL:    $url/mcp" -ForegroundColor White -BackgroundColor DarkGreen
        Write-Host "============================================" -ForegroundColor Green
        Write-Host ""
        Write-Host "  Paste this into ChatGPT / VS Code MCP connector:" -ForegroundColor Yellow
        Write-Host "  $url/mcp" -ForegroundColor White
        Write-Host ""
    }
    else {
        Write-Host "[!] Could not find tunnel URL in log. Check tunnel.log" -ForegroundColor Red
    }

    return $tunnelProc
}

# Start initial tunnel
$tunnelProc = Start-Tunnel

# Monitor loop — restart tunnel if it dies
Write-Host "[*] Monitoring tunnel (Ctrl+C to stop)..." -ForegroundColor Cyan
try {
    while ($true) {
        Start-Sleep -Seconds 5

        # Check if server is still alive
        if ($serverProc.HasExited) {
            Write-Host "[!] Server process died. Exiting." -ForegroundColor Red
            break
        }

        # Check if tunnel is still alive
        if ($tunnelProc.HasExited) {
            Write-Host "[!] Tunnel dropped. Restarting in 3 seconds..." -ForegroundColor Yellow
            Start-Sleep -Seconds 3
            $tunnelProc = Start-Tunnel
        }
    }
}
finally {
    # Cleanup on exit
    Write-Host "`n[*] Shutting down..." -ForegroundColor Yellow
    if (-not $serverProc.HasExited) { Stop-Process -Id $serverProc.Id -Force -ErrorAction SilentlyContinue }
    if (-not $tunnelProc.HasExited) { Stop-Process -Id $tunnelProc.Id -Force -ErrorAction SilentlyContinue }
    Write-Host "[+] Stopped." -ForegroundColor Green
}
