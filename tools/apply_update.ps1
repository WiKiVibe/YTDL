# Swaps <Root>\app for the update unpacked in <Root>\_update\YTDL, then restarts YTDL.
# Started by src/updater.py from a copy in %TEMP%; waits for the app process to exit.
param(
    [Parameter(Mandatory = $true)][int]$ProcessId,
    [Parameter(Mandatory = $true)][string]$Root
)

$ErrorActionPreference = "Stop"
$logFile = Join-Path $env:TEMP "YTDL-update.log"
$app = Join-Path $Root "app"
$backup = Join-Path $Root "app.old"
$staging = Join-Path $Root "_update"
$package = Join-Path $staging "YTDL"

function Write-Log($message) {
    Add-Content -LiteralPath $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $message) -Encoding UTF8
}

function Start-App {
    $launcher = Join-Path $app "run.vbs"
    if (Test-Path -LiteralPath $launcher) {
        Start-Process -FilePath "wscript.exe" -ArgumentList ('"{0}"' -f $launcher)
    }
}

Write-Log "update started: root=$Root pid=$ProcessId"
Wait-Process -Id $ProcessId -Timeout 60 -ErrorAction SilentlyContinue
if (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) {
    Write-Log "app is still running; update cancelled"
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
    exit 1
}

try {
    if (Test-Path -LiteralPath $backup) {
        Remove-Item -LiteralPath $backup -Recurse -Force
    }
    # The Flet window process may hold files a moment longer than Python.
    for ($try = 1; ; $try++) {
        try {
            Rename-Item -LiteralPath $app -NewName "app.old"
            break
        } catch {
            if ($try -ge 30) { throw }
            Start-Sleep -Seconds 1
        }
    }
    try {
        Move-Item -LiteralPath (Join-Path $package "app") -Destination $app
        Get-ChildItem -LiteralPath $package -File | Copy-Item -Destination $Root -Force
    } catch {
        Write-Log "install failed, restoring previous version: $_"
        if (Test-Path -LiteralPath $app) {
            Remove-Item -LiteralPath $app -Recurse -Force
        }
        Rename-Item -LiteralPath $backup -NewName "app"
        throw
    }
    Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
    Write-Log "update installed"
} catch {
    Write-Log "update failed: $_"
} finally {
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
    Start-App
}
