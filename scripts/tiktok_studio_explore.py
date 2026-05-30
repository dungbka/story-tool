#!/usr/bin/env python3
"""
Explore / POC: TikTok Studio web upload + native schedule (Playwright).

Session: persistent profile at .tiktok-studio-profile/ (gitignored).

Setup:
  python3 -m venv .venv-tiktok
  .venv-tiktok/bin/pip install -r scripts/requirements-tiktok-studio.txt
  .venv-tiktok/bin/playwright install chromium

Usage:
  # 1) Login once (headed) — solve captcha in browser, then press Enter in terminal
  .venv-tiktok/bin/python scripts/tiktok_studio_explore.py login

  # 2) Dump upload-page selectors (after login)
  .venv-tiktok/bin/python scripts/tiktok_studio_explore.py probe

  # 3) Fill upload form + schedule time; stops before final confirm (default)
  .venv-tiktok/bin/python scripts/tiktok_studio_explore.py dry-run \\
    --video /path/to/video.mp4 \\
    --caption "Caption thử #fyp" \\
    --schedule-at "2026-06-01T21:00:00+07:00"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import json
import re
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from tiktok_studio_lib import (
    DEFAULT_PROFILE_DIR,
    PROBE_DIR,
    STUDIO_UPLOAD_URL,
    is_login_url,
    is_upload_url,
)

VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
SCHEDULE_MIN_AHEAD = timedelta(minutes=30)
SCHEDULE_MAX_AHEAD = timedelta(days=10)


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "Playwright not installed. Run:\n"
            "  python3 -m venv .venv-tiktok\n"
            "  .venv-tiktok/bin/pip install -r scripts/requirements-tiktok-studio.txt\n"
            "  .venv-tiktok/bin/playwright install chromium\n"
        ) from exc


def _launch_persistent(headed: bool, profile_dir: Path):
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    profile_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    try:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=not headed,
            viewport={"width": 1440, "height": 900},
            locale="vi-VN",
            args=["--disable-blink-features=AutomationControlled"],
        )
    except PlaywrightError as exc:
        pw.stop()
        if "already in use" in str(exc).lower() or "existing browser session" in str(exc).lower():
            raise SystemExit(
                "Profile Chromium đang mở (cửa sổ login/probe còn chạy). "
                "Đóng hết browser Playwright rồi chạy lại."
            ) from exc
        raise
    page = context.pages[0] if context.pages else context.new_page()
    return pw, context, page


def _wait_studio_ready(page, extra_ms: int = 5000) -> None:
    """TikTok Studio rarely reaches networkidle — use DOM + short settle."""
    page.wait_for_load_state("domcontentloaded", timeout=90_000)
    page.wait_for_timeout(extra_ms)


def _goto_upload(page, timeout_ms: int = 120_000) -> str:
    page.goto(STUDIO_UPLOAD_URL, wait_until="domcontentloaded", timeout=timeout_ms)
    page.wait_for_timeout(2500)
    return page.url


def _wait_for_upload_page(page, timeout_sec: int = 600) -> bool:
    """Wait until upload URL (not login). User completes login in browser."""
    import time

    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        url = page.url
        if is_upload_url(url) and not is_login_url(url):
            return True
        page.wait_for_timeout(1500)
    return False


def cmd_login(profile_dir: Path, wait_sec: int) -> int:
    _require_playwright()
    pw, context, page = _launch_persistent(headed=True, profile_dir=profile_dir)
    try:
        url = _goto_upload(page)
        print(f"Opened: {url}")
        if is_login_url(url):
            print(
                "\nĐăng nhập trong cửa sổ Chromium (QR / Google / phone).\n"
                "Sau khi vào được trang Upload TikTok Studio, quay lại terminal.\n"
            )
            if not _wait_for_upload_page(page, timeout_sec=wait_sec):
                print("Hết thời gian chờ — chưa vào được trang upload.", file=sys.stderr)
                return 1
        else:
            print("Có vẻ đã đăng nhập (URL upload).")

        page.wait_for_timeout(2000)
        print(f"OK — session lưu tại: {profile_dir}")
        print(f"URL hiện tại: {page.url}")
        input("\nNhấn Enter để đóng browser...")
        return 0
    finally:
        context.close()
        pw.stop()


def _collect_probe(page) -> dict[str, Any]:
    data: dict[str, Any] = {"url": page.url, "title": page.title()}

    file_inputs = page.locator('input[type="file"]')
    data["file_inputs"] = file_inputs.count()

    buttons: list[dict[str, str]] = []
    for loc in page.locator("button").all()[:80]:
        try:
            text = (loc.inner_text(timeout=500) or "").strip()
            if text:
                buttons.append({"text": text[:120]})
        except Exception:
            pass
    data["buttons_sample"] = buttons

    keywords = re.compile(
        r"schedule|lên lịch|đăng|post|upload|video|caption|mô tả|description",
        re.I,
    )
    hits: list[dict[str, str]] = []
    for sel in ("button", "a", "[role='button']", "label", "span"):
        for loc in page.locator(sel).all()[:120]:
            try:
                text = (loc.inner_text(timeout=300) or "").strip()
            except Exception:
                continue
            if text and keywords.search(text):
                hits.append({"selector": sel, "text": text[:160]})
    # dedupe by text
    seen: set[str] = set()
    unique_hits = []
    for h in hits:
        if h["text"] not in seen:
            seen.add(h["text"])
            unique_hits.append(h)
    data["keyword_hits"] = unique_hits[:40]

    data["contenteditable_count"] = page.locator("[contenteditable='true']").count()
    data["textarea_count"] = page.locator("textarea").count()

    return data


def _save_probe_artifacts(page, data: dict[str, Any], prefix: str = "probe") -> tuple[Path, Path]:
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    shot = PROBE_DIR / f"{prefix}.png"
    out = PROBE_DIR / f"{prefix}.json"
    page.screenshot(path=str(shot), full_page=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out, shot


def cmd_probe(profile_dir: Path, headed: bool) -> int:
    _require_playwright()
    pw, context, page = _launch_persistent(headed=headed, profile_dir=profile_dir)
    try:
        url = _goto_upload(page)
        if is_login_url(url):
            data = {"error": "not_logged_in", "url": url}
            _save_probe_artifacts(page, data, prefix="probe-failed")
            print(
                "Chưa đăng nhập — chạy: python scripts/tiktok_studio_explore.py login\n"
                f"Đã lưu: {PROBE_DIR}/probe-failed.json",
                file=sys.stderr,
            )
            return 1

        _wait_studio_ready(page)
        data = _collect_probe(page)
        out, shot = _save_probe_artifacts(page, data)

        print(json.dumps(data, ensure_ascii=False, indent=2))
        print(f"\nSaved: {out}\n       {shot}")
        return 0
    except Exception as exc:
        PROBE_DIR.mkdir(parents=True, exist_ok=True)
        err_data = {"error": str(exc), "url": page.url}
        try:
            _save_probe_artifacts(page, err_data, prefix="probe-error")
            print(f"Lỗi đã lưu: {PROBE_DIR}/probe-error.json", file=sys.stderr)
        except Exception:
            pass
        raise
    finally:
        context.close()
        pw.stop()


def _parse_schedule_at(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VIETNAM)
    return dt.astimezone(VIETNAM)


def _validate_schedule_window(when: datetime) -> None:
    now = datetime.now(VIETNAM)
    if when < now + SCHEDULE_MIN_AHEAD:
        raise ValueError(
            f"schedule-at phải >= 30 phút sau hiện tại ({now.isoformat()})"
        )
    if when > now + SCHEDULE_MAX_AHEAD:
        raise ValueError("TikTok native schedule: tối đa ~10 ngày trước")


def _set_file_on_upload(page, video: Path) -> None:
    video = video.resolve()
    if not video.is_file():
        raise FileNotFoundError(video)

    inputs = page.locator('input[type="file"]')
    n = inputs.count()
    if n == 0:
        raise RuntimeError("Không thấy input[type=file] — UI có thể đổi hoặc chưa load xong.")

    inputs.first.set_input_files(str(video))
    print(f"Đã chọn file: {video}")


def _wait_upload_complete(page, timeout_ms: int = 600_000) -> None:
    """Chờ TikTok báo đã tải video lên (file lớn có thể vài phút)."""
    done = page.get_by_text(re.compile(r"đã tải lên|uploaded", re.I))
    done.first.wait_for(state="visible", timeout=timeout_ms)
    print("Upload hoàn tất (Đã tải lên).")
    page.wait_for_timeout(2000)


def _dismiss_studio_modals(page, rounds: int = 5) -> None:
    """Đóng popup Studio sau upload (kiểm tra bản quyền, tooltip mới…)."""
    dismiss_labels = [
        re.compile(r"cho phép", re.I),
        re.compile(r"^bật$", re.I),
        re.compile(r"^hủy$", re.I),
        re.compile(r"đã hiểu", re.I),
        re.compile(r"^ok$", re.I),
        re.compile(r"got it", re.I),
        re.compile(r"^đóng$", re.I),
    ]
    for _ in range(rounds):
        clicked = False
        for pat in dismiss_labels:
            btn = page.get_by_role("button", name=pat)
            if btn.count() > 0:
                try:
                    btn.first.click(timeout=2000)
                    print(f"Đã đóng modal: {pat.pattern}")
                    page.wait_for_timeout(800)
                    clicked = True
                except Exception:
                    pass
        overlay = page.locator(".TUXModal-overlay[data-transition-status='open']")
        if overlay.count() == 0 and not clicked:
            break
        if not clicked:
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)


def _fill_caption(page, caption: str) -> None:
    _dismiss_studio_modals(page)

    # Ô mô tả chính (Draft.js), không phải combobox hashtag.
    desc = page.locator(".public-DraftEditor-content[contenteditable='true']")
    if desc.count() == 0:
        desc = page.locator("[contenteditable='true']").filter(
            has=page.locator("[data-text='true']")
        )
    if desc.count() == 0:
        desc = page.get_by_role("combobox").locator("[contenteditable='true']")

    if desc.count() > 0:
        editor = desc.first
        editor.click(force=True, timeout=15_000)
        page.keyboard.press("Meta+a")
        page.keyboard.press("Backspace")
        page.keyboard.type(caption, delay=10)
        print("Đã điền caption (Draft editor).")
        return

    areas = page.locator("textarea")
    if areas.count() > 0:
        areas.first.fill(caption)
        print("Đã điền caption (textarea).")
        return

    raise RuntimeError("Không tìm thấy ô caption (Draft editor / textarea).")


def _enable_schedule(page) -> None:
    _dismiss_studio_modals(page)
    patterns = [
        re.compile(r"lên lịch", re.I),
        re.compile(r"đặt lịch", re.I),
        re.compile(r"schedule", re.I),
    ]
    for pat in patterns:
        # Radio / label thường nằm gần "Đăng ngay"
        radio = page.get_by_role("radio", name=pat)
        if radio.count() > 0:
            radio.first.click(force=True)
            print(f"Đã chọn schedule (radio): {pat.pattern}")
            page.wait_for_timeout(1500)
            _dismiss_studio_modals(page)  # "Cho phép lưu video…"
            return
        label = page.get_by_text(pat, exact=False)
        if label.count() > 0:
            label.first.click(force=True)
            print(f"Đã bấm schedule (text): {pat.pattern}")
            page.wait_for_timeout(1500)
            return
        btn = page.get_by_role("button", name=pat)
        if btn.count() > 0:
            btn.first.click(force=True)
            print(f"Đã bấm schedule (button): {pat.pattern}")
            page.wait_for_timeout(1500)
            return

    raise RuntimeError(
        "Không tìm thấy Lên lịch / Schedule — xem dry-run-before-confirm.png."
    )


def _click_visible_exact_text(page, text: str) -> bool:
    """Click phần tử visible có text khớp chính xác (picker giờ/ngày)."""
    loc = page.get_by_text(text, exact=True)
    for i in range(loc.count() - 1, -1, -1):
        el = loc.nth(i)
        try:
            if el.is_visible():
                el.click(timeout=3000)
                return True
        except Exception:
            continue
    return False


def _pick_time_readonly(page, when: datetime) -> None:
    time_in = None
    for inp in page.locator("input[readonly][type='text']").all():
        val = (inp.input_value() or "").strip()
        if re.fullmatch(r"\d{1,2}:\d{2}", val):
            time_in = inp
            break
    if not time_in:
        raise RuntimeError("Không tìm thấy ô giờ (readonly).")

    hour = when.strftime("%H")
    minute = when.strftime("%M")
    time_in.click(force=True)
    page.wait_for_timeout(800)

    # Picker 2 cột: giờ rồi phút (thử HH và H không leading zero)
    if not _click_visible_exact_text(page, hour):
        _click_visible_exact_text(page, str(int(hour)))
    page.wait_for_timeout(300)
    if not _click_visible_exact_text(page, minute):
        raise RuntimeError(f"Không chọn được phút {minute} trong picker.")
    page.wait_for_timeout(300)
    print(f"Đã chọn giờ: {hour}:{minute}")


def _pick_date_readonly(page, when: datetime) -> None:
    date_in = None
    for inp in page.locator("input[readonly][type='text']").all():
        val = (inp.input_value() or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
            date_in = inp
            break
    if not date_in:
        raise RuntimeError("Không tìm thấy ô ngày (readonly).")

    date_iso = when.strftime("%Y-%m-%d")
    day = str(when.day)
    date_in.click(force=True)
    page.wait_for_timeout(800)

    # Calendar: bấm đúng ngày trong tháng hiện tại trên picker
    if not _click_visible_exact_text(page, day):
        raise RuntimeError(f"Không chọn được ngày {day} trên lịch.")

    page.wait_for_timeout(300)
    # Đóng picker nếu còn mở
    page.keyboard.press("Escape")
    val = date_in.input_value()
    print(f"Đã chọn ngày: {val} (mục tiêu {date_iso})")


def _set_schedule_datetime(page, when: datetime) -> None:
    """Chọn giờ/ngày qua picker readonly của TikTok Studio."""
    _dismiss_studio_modals(page)
    _pick_time_readonly(page, when)
    _pick_date_readonly(page, when)


def _confirm_post_while_checks_pending(page) -> None:
    """Modal: kiểm tra nội dung vẫn chạy — bấm 'Đăng ngay' để lên lịch."""
    heading = page.get_by_text(re.compile(r"tiếp tục đăng", re.I))
    if heading.count() == 0:
        return
    post_now = page.get_by_role("button", name=re.compile(r"đăng ngay", re.I))
    if post_now.count() == 0:
        post_now = page.locator("button").filter(has_text=re.compile(r"^đăng ngay$", re.I))
    if post_now.count() > 0:
        post_now.first.click(force=True)
        print("Đã bấm 'Đăng ngay' (modal kiểm tra nội dung chưa xong).")
        page.wait_for_timeout(5000)


def _submit_scheduled_post(page) -> None:
    """Bấm nút hồng 'Lên lịch' ở footer (không phải radio)."""
    _dismiss_studio_modals(page)

    for anchor in ("Lưu bản nháp", "Hủy bỏ", "Thời điểm đăng"):
        loc = page.get_by_text(anchor, exact=False)
        if loc.count() > 0:
            loc.first.scroll_into_view_if_needed()
            break

    submit = page.locator("button").filter(has_text=re.compile(r"^lên lịch$", re.I))
    if submit.count() == 0:
        submit = page.get_by_role("button", name=re.compile(r"^lên lịch$", re.I))
    if submit.count() == 0:
        raise RuntimeError("Không tìm thấy nút footer 'Lên lịch' để đăng.")

    submit.last.scroll_into_view_if_needed()
    submit.last.click(force=True, timeout=20_000)
    print("Đã bấm nút footer 'Lên lịch'.")
    page.wait_for_timeout(2000)

    _confirm_post_while_checks_pending(page)
    _dismiss_studio_modals(page)

    success = page.get_by_text(
        re.compile(
            r"đã lên lịch|đã được lên lịch|scheduled|đăng theo lịch|thành công|đã lưu",
            re.I,
        )
    )
    if success.count() > 0:
        print("TikTok báo lên lịch thành công.")
        return

    if "tiktokstudio/upload" not in page.url:
        print(f"Đã rời trang upload → {page.url}")
        return

    print(
        "Đã gửi lệnh lên lịch — mở Studio → Bài đăng → tab Đã lên lịch để xác nhận.",
        file=sys.stderr,
    )


def cmd_dry_run(
    profile_dir: Path,
    video: Path,
    caption: str,
    schedule_at: str,
    headed: bool,
    confirm: bool,
) -> int:
    _require_playwright()
    when = _parse_schedule_at(schedule_at)
    _validate_schedule_window(when)

    pw, context, page = _launch_persistent(headed=headed, profile_dir=profile_dir)
    try:
        url = _goto_upload(page)
        if is_login_url(url):
            print("Chưa đăng nhập — chạy lệnh `login` trước.", file=sys.stderr)
            return 1

        _wait_studio_ready(page, extra_ms=3000)

        _set_file_on_upload(page, video)
        _wait_upload_complete(page)

        _fill_caption(page, caption)
        _enable_schedule(page)
        _set_schedule_datetime(page, when)

        PROBE_DIR.mkdir(parents=True, exist_ok=True)
        shot = PROBE_DIR / "dry-run-before-confirm.png"
        page.screenshot(path=str(shot), full_page=True)
        print(f"Screenshot: {shot}")

        if confirm:
            _submit_scheduled_post(page)
            after = PROBE_DIR / "after-confirm.png"
            page.screenshot(path=str(after), full_page=True)
            print(f"Screenshot sau đăng: {after}")
        else:
            print(
                "\nDRY-RUN: không bấm Schedule cuối. Kiểm tra browser/screenshot.\n"
                "Để thật schedule: thêm --confirm (cẩn thận).\n"
            )
            if headed:
                input("Nhấn Enter để đóng browser...")

        return 0
    except Exception as exc:
        err_shot = PROBE_DIR / "dry-run-error.png"
        try:
            page.screenshot(path=str(err_shot), full_page=True)
            print(f"Lỗi — screenshot: {err_shot}", file=sys.stderr)
        except Exception:
            pass
        raise
    finally:
        context.close()
        pw.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="TikTok Studio web automation POC")
    parser.add_argument(
        "--profile-dir",
        type=Path,
        default=DEFAULT_PROFILE_DIR,
        help="Playwright persistent profile (session cookies)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_login = sub.add_parser("login", help="Headed login; save session to profile dir")
    p_login.add_argument("--wait-sec", type=int, default=600)

    p_probe = sub.add_parser("probe", help="Dump upload page structure (needs login)")
    p_probe.add_argument("--headed", action="store_true", help="Show browser window")

    p_dry = sub.add_parser("dry-run", help="Upload + fill schedule; no final confirm by default")
    p_dry.add_argument("--video", type=Path, required=True)
    p_dry.add_argument("--caption", required=True)
    p_dry.add_argument("--schedule-at", required=True, help="ISO datetime, e.g. 2026-06-01T21:00:00+07:00")
    p_dry.add_argument("--headed", action="store_true")
    p_dry.add_argument(
        "--confirm",
        action="store_true",
        help="Actually click final Schedule (posts to TikTok queue)",
    )

    args = parser.parse_args()
    profile_dir: Path = args.profile_dir

    if args.cmd == "login":
        return cmd_login(profile_dir, wait_sec=args.wait_sec)
    if args.cmd == "probe":
        return cmd_probe(profile_dir, headed=args.headed)
    if args.cmd == "dry-run":
        return cmd_dry_run(
            profile_dir,
            video=args.video,
            caption=args.caption,
            schedule_at=args.schedule_at,
            headed=args.headed,
            confirm=args.confirm,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
