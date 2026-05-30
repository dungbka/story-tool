"""Enode.vn rotating HTTP proxy for ElevenLabs API calls."""

from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from urllib.parse import quote

import requests
from requests.exceptions import SSLError

_last_rotate_monotonic = 0.0
_ENODE_WAIT_RE = re.compile(r"(\d+)\s*gi[aâ]y", re.IGNORECASE)


@dataclass(frozen=True)
class ProxyConfig:
    host: str
    port: int
    user: str
    password: str
    change_ip_url: str
    min_interval_sec: float = 15.0

    @property
    def enabled(self) -> bool:
        return bool(self.host and self.port and self.user and self.password)

    def requests_proxies(self) -> dict[str, str]:
        url = self.proxy_url()
        return {"http": url, "https": url}

    def proxy_url(self) -> str:
        user = quote(self.user, safe="")
        password = quote(self.password, safe="")
        return f"http://{user}:{password}@{self.host}:{self.port}"


def proxy_enabled() -> bool:
    flag = os.environ.get("ELEVENLABS_USE_PROXY", "").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    if flag in ("1", "true", "yes", "on"):
        return load_proxy_config().enabled
    return load_proxy_config().enabled


def load_proxy_config() -> ProxyConfig:
    host = os.environ.get("ENODE_PROXY_HOST", "").strip()
    port_raw = os.environ.get("ENODE_PROXY_PORT", "").strip()
    port = int(port_raw) if port_raw.isdigit() else 0
    user = os.environ.get("ENODE_PROXY_USER", "").strip()
    password = os.environ.get("ENODE_PROXY_PASSWORD", "").strip()
    change_ip_url = os.environ.get("ENODE_PROXY_CHANGE_IP_URL", "").strip()
    interval = float(os.environ.get("ENODE_PROXY_MIN_INTERVAL_SEC", "15") or "15")
    return ProxyConfig(
        host=host,
        port=port,
        user=user,
        password=password,
        change_ip_url=change_ip_url,
        min_interval_sec=max(interval, 15.0),
    )


def max_proxy_rotations() -> int:
    raw = os.environ.get("ELEVENLABS_PROXY_MAX_ROTATIONS", "5").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 5


def _fetch_change_ip(url: str) -> tuple[int, str]:
    try:
        resp = requests.get(url, timeout=60)
        return resp.status_code, (resp.text or "").strip()
    except SSLError:
        proc = subprocess.run(
            ["curl", "-sS", url, "-w", "\n%{http_code}", "--max-time", "60"],
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"curl change IP failed: {err}") from None
        raw = proc.stdout
        if raw.rfind(b"\n") == -1:
            raise RuntimeError("curl change IP returned unexpected output")
        body_bytes, status_raw = raw.rsplit(b"\n", 1)
        status = int(status_raw.decode("ascii", errors="replace") or "0")
        return status, body_bytes.decode("utf-8", errors="replace").strip()


def _enode_wait_seconds(body: str) -> int | None:
    m = _ENODE_WAIT_RE.search(body)
    if m:
        return int(m.group(1))
    return None


def rotate_proxy_ip(*, reason: str = "") -> str:
    """
    Hit Enode change-IP URL. Enforces min interval (default 15s) between rotations.
    Returns response body (often new IP info).
    """
    global _last_rotate_monotonic
    cfg = load_proxy_config()
    if not cfg.change_ip_url:
        raise RuntimeError("ENODE_PROXY_CHANGE_IP_URL is not set")

    now = time.monotonic()
    elapsed = now - _last_rotate_monotonic
    if _last_rotate_monotonic > 0 and elapsed < cfg.min_interval_sec:
        wait = cfg.min_interval_sec - elapsed
        print(f"Proxy rotate cooldown {wait:.0f}s…", flush=True)
        time.sleep(wait)

    label = f" ({reason})" if reason else ""
    print(f"Rotating proxy IP via Enode{label}…", flush=True)

    for attempt in range(2):
        status, body = _fetch_change_ip(cfg.change_ip_url)
        _last_rotate_monotonic = time.monotonic()
        if status < 400:
            if body:
                print(f"Enode: {body[:300]}", flush=True)
            time.sleep(2)
            return body
        wait_sec = _enode_wait_seconds(body)
        if wait_sec is not None and attempt == 0:
            print(f"Enode: chờ {wait_sec}s rồi đổi IP lại…", flush=True)
            time.sleep(wait_sec + 1)
            continue
        raise RuntimeError(f"Enode change IP HTTP {status}: {body[:500]}")

    raise RuntimeError("Enode change IP failed after retry")
