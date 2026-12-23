# How to publish a GitHub Release

This project ships **source on git** and **portable ZIP on Releases**. The app's in-app updater reads the latest GitHub Release, so the release layout below matters.

## Every release

### 1. Bump the version

Edit `src/version.py` (the only place the version lives):

```python
APP_VERSION = "1.0.5"  # must match the Release tag (v1.0.5)
BUILD_NUMBER = 5       # macOS CFBundleVersion; bump only when shipping a new Mac build
```

Commit and push.

### 2. Build the Windows ZIP

Prerequisites on the build PC (all git-ignored):

- `python\python.exe`: Python 3.14 with pip (same minor version as the embedded Python in `package.ps1`)
- `bin\deno.exe`: run `tools\install_deno.ps1`
- `runtime\flet\`: the Flet desktop client, with `.ytdl-runtime-version` equal to the Flet version pinned in `requirements.txt`

```powershell
.\package.ps1
```

`package.ps1` checks those versions, installs `requirements.txt` cleanly into the embedded Python, checks that the staged app imports, and writes `dist\YTDL-WIN.zip`.

### 3. Build the macOS ZIP (only for a Mac release)

```sh
./build_macos_app.command
```

Artifact: `dist/YTDL-MAC.zip`.

### 4. Create the GitHub Release

1. GitHub → **Releases** → **Draft a new release**
2. Tag `v1.0.5`, title `YTDL v1.0.5`
3. Write the user-facing changes. **They are shown in the in-app update dialog** (Markdown).
4. Attach `dist\YTDL-WIN.zip` (and `dist/YTDL-MAC.zip` when there is a Mac build)
5. Publish

How the in-app updater uses it:

- Windows users are asked to update only when the release has an asset named exactly `YTDL-WIN.zip`. The download is checked against the SHA-256 digest GitHub shows for the asset, then `tools\apply_update.ps1` swaps the `app` folder after YTDL closes and starts the new version. Settings live in `%LOCALAPPDATA%\YTDL` and are kept.
- macOS users are notified only when the release has `YTDL-MAC.zip`; they get the release page to download it.
- v1.0.3 and older have no in-app updater, and the one in v1.0.4 and v1.0.5 always fails: those users download the ZIP manually once.

## Checklist before upload

- [ ] Unzip `YTDL-WIN.zip` into a clean folder and run `01.Install.bat`
- [ ] Launch via shortcut / `02.RUN.bat`
- [ ] Download one short public video, and one audio-only file
- [ ] Optional: test "下載頻道主 CC 字幕"
- [ ] From the previous version, started with `02.RUN.bat` or the shortcut (not from another folder), accept the update dialog and confirm the new version starts with settings intact
- [ ] Open `YTDL.app` from `YTDL-MAC.zip` on an Apple Silicon Mac (Mac releases only)

## What not to do

- Do not rename the assets: the updater looks for `YTDL-WIN.zip` / `YTDL-MAC.zip`
- Do not commit `dist\`, `python\`, `runtime\` or `bin\`
