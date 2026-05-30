"""Shared constants for TikTok Studio web automation (Playwright)."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE_DIR = REPO_ROOT / ".tiktok-studio-profile"
PROBE_DIR = REPO_ROOT / "tasks" / ".tiktok-studio-probe"

# Redirects to /login when session missing.
STUDIO_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload?lang=vi-VN"
STUDIO_HOME_URL = "https://www.tiktok.com/tiktokstudio"

LOGIN_PATH_FRAGMENT = "/login"


def is_login_url(url: str) -> bool:
    return LOGIN_PATH_FRAGMENT in url


def is_upload_url(url: str) -> bool:
    return "tiktokstudio/upload" in url
