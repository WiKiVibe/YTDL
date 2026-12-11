"""Single source of truth for the app version and project links.

Bump APP_VERSION together with the GitHub Release tag (v1.0.4 ↔ "1.0.4").
package.ps1 and build_macos_app.command read these values.
"""

APP_VERSION = "1.0.4"
BUILD_NUMBER = 4  # macOS CFBundleVersion; bump only when shipping a new Mac build

GITHUB_REPO = "WiKiVibe/YTDL"
WEBSITE_URL = "https://wikivibe.win/"
SUPPORT_URL = "https://portaly.cc/WiKiVibe"
