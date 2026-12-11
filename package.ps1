#Requires -Version 5.1
# Builds dist\YTDL-WIN.zip: embedded Python + a clean install of requirements.txt + the app.
# Needs python\python.exe (same minor version as the embed), bin\deno.exe and runtime\flet.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonVersion = "3.14.6"
$embedName = "python-$pythonVersion-embed-amd64.zip"
$embedCache = Join-Path $root "cache\$embedName"
$buildPython = Join-Path $root "python\python.exe"
$requirements = Join-Path $root "requirements.txt"
$dist = Join-Path $root "dist"
$staging = Join-Path $dist "YTDL"
$app = Join-Path $staging "app"
$zip = Join-Path $dist "YTDL-WIN.zip"

function Fail($message) { throw "package.ps1: $message" }

function Write-Ascii($path, [string[]]$lines) {
    [IO.File]::WriteAllText($path, ($lines -join "`r`n") + "`r`n", [Text.Encoding]::ASCII)
}

function New-Zip($sourceDir, $zipPath) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    $base = (Split-Path -Parent $sourceDir).TrimEnd("\").Length + 1
    $archive = [IO.Compression.ZipFile]::Open($zipPath, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in Get-ChildItem -LiteralPath $sourceDir -Recurse -File -Force) {
            $name = $file.FullName.Substring($base).Replace("\", "/")
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive, $file.FullName, $name, [IO.Compression.CompressionLevel]::Optimal)
        }
    } finally {
        $archive.Dispose()
    }
}

# --- consistency checks -------------------------------------------------------

$version = [regex]::Match((Get-Content -Raw (Join-Path $root "src\version.py")), 'APP_VERSION\s*=\s*"([^"]+)"').Groups[1].Value
if (-not $version) { Fail "APP_VERSION not found in src\version.py" }

$fletPin = [regex]::Match((Get-Content -Raw $requirements), 'flet(\[[^\]]*\])?==([\d.]+)').Groups[2].Value
$runtimeVersionFile = Join-Path $root "runtime\flet\.ytdl-runtime-version"
if (-not (Test-Path (Join-Path $root "runtime\flet\flet.exe"))) { Fail "runtime\flet\flet.exe is missing" }
$runtimeVersion = if (Test-Path $runtimeVersionFile) { (Get-Content -Raw $runtimeVersionFile).Trim() } else { "" }
if ($runtimeVersion -ne $fletPin) { Fail "runtime\flet is '$runtimeVersion' but requirements.txt pins flet $fletPin" }
if (-not (Test-Path (Join-Path $root "bin\deno.exe"))) { Fail "bin\deno.exe is missing (tools\install_deno.ps1)" }

if (-not (Test-Path $buildPython)) { Fail "python\python.exe is missing" }
$buildMinor = (& $buildPython -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
$embedMinor = ($pythonVersion -split "\.")[0..1] -join "."
if ($buildMinor -ne $embedMinor) { Fail "python\python.exe is $buildMinor but the embed is $embedMinor" }

Write-Host "Packaging YTDL $version (Python $pythonVersion, Flet $fletPin)"

# --- staging ------------------------------------------------------------------

if (-not (Test-Path $embedCache)) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $embedCache) | Out-Null
    Write-Host "Downloading $embedName"
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$pythonVersion/$embedName" -OutFile $embedCache
}

if (Test-Path $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
New-Item -ItemType Directory -Force -Path $app | Out-Null

$python = Join-Path $app "python"
Expand-Archive -LiteralPath $embedCache -DestinationPath $python
$pth = Get-ChildItem -LiteralPath $python -Filter "python*._pth" | Select-Object -First 1
$lines = @(Get-Content -LiteralPath $pth.FullName | Where-Object { $_ -notmatch "^#?import site$" -and $_ -ne "Lib\site-packages" })
Write-Ascii $pth.FullName ($lines + "Lib\site-packages", "import site")

$sitePackages = Join-Path $python "Lib\site-packages"
Write-Host "Installing requirements..."
& $buildPython -m pip install --disable-pip-version-check --no-compile --no-warn-script-location `
    --only-binary=:all: --target $sitePackages -r $requirements
if ($LASTEXITCODE -ne 0) { Fail "pip install failed" }
Remove-Item -LiteralPath (Join-Path $sitePackages "bin") -Recurse -Force -ErrorAction SilentlyContinue

Copy-Item -LiteralPath (Join-Path $root "main.py"), (Join-Path $root "install.bat"), (Join-Path $root "run.vbs") -Destination $app
Copy-Item -LiteralPath (Join-Path $root "src") -Destination $app -Recurse
New-Item -ItemType Directory -Force -Path (Join-Path $app "pic"), (Join-Path $app "tools"), (Join-Path $app "bin"), (Join-Path $app "runtime") | Out-Null
foreach ($name in "BG.jpg", "Bubble-tea.png", "YTDL_LOGO.ico", "YTDL_LOGO.png") {
    Copy-Item -LiteralPath (Join-Path $root "pic\$name") -Destination (Join-Path $app "pic")
}
Copy-Item -LiteralPath (Join-Path $root "tools\apply_update.ps1") -Destination (Join-Path $app "tools")
Copy-Item -LiteralPath (Join-Path $root "bin\deno.exe") -Destination (Join-Path $app "bin")
Copy-Item -LiteralPath (Join-Path $root "runtime\flet") -Destination (Join-Path $app "runtime") -Recurse

Write-Ascii (Join-Path $staging "01.Install.bat") @(
    "@echo off",
    "if not exist ""%~dp0app\install.bat"" (",
    "    echo Missing app files. Please unzip the whole folder again.",
    "    pause",
    "    exit /b 1",
    ")",
    "call ""%~dp0app\install.bat"""
)
Write-Ascii (Join-Path $staging "02.RUN.bat") @(
    "@echo off",
    "if not exist ""%~dp0app\run.vbs"" (",
    "    echo Missing app files. Please unzip the whole folder again.",
    "    pause",
    "    exit /b 1",
    ")",
    "wscript.exe ""%~dp0app\run.vbs"""
)
Copy-Item -LiteralPath (Join-Path $root "README-share.txt") -Destination (Join-Path $staging "README.txt")

Get-ChildItem -LiteralPath $staging -Recurse -Directory -Filter "__pycache__" -Force | Remove-Item -Recurse -Force

# --- smoke test with the staged interpreter -----------------------------------

$check = "import sys; sys.path.insert(0, sys.argv[1]); import flet, flet_desktop, yt_dlp, yt_dlp_ejs, imageio_ffmpeg, src.app; " +
         "assert flet.version.flet_version == sys.argv[2], flet.version.flet_version"
& (Join-Path $python "python.exe") -c $check $app $fletPin
if ($LASTEXITCODE -ne 0) { Fail "the staged app does not import" }
Get-ChildItem -LiteralPath $staging -Recurse -Directory -Filter "__pycache__" -Force | Remove-Item -Recurse -Force

New-Zip $staging $zip
Remove-Item -LiteralPath $staging -Recurse -Force
Write-Host ("Created {0} ({1:N1} MB)" -f $zip, ((Get-Item $zip).Length / 1MB))
