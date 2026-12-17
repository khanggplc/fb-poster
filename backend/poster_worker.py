"""Worker chạy ngầm để đăng nhập và đăng bài lên nhóm Facebook bằng Playwright."""

import random
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

import db

ROOT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = ROOT_DIR / "browser_profile"
IMAGES_DIR = ROOT_DIR / "images"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class PosterManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.status: str = "idle"  # idle | running | login | stopping
        self.logs: deque[str] = deque(maxlen=300)
        self.current_group: str = ""
        self.progress: str = "0/0"

    def log(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.logs.append(f"[{ts}] {message}")

    def get_state(self) -> dict:
        return {
            "status": self.status,
            "current_group": self.current_group,
            "progress": self.progress,
            "logs": list(self.logs),
            "profile_exists": (PROFILE_DIR / "Default").exists() or any(PROFILE_DIR.glob("*")) if PROFILE_DIR.exists() else False,
        }

    def start_login(self) -> bool:
        with self._lock:
            if self.status != "idle":
                return False
            self.status = "login"
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_login, daemon=True)
            self._thread.start()
            return True

    def start_posting(self) -> bool:
        with self._lock:
            if self.status != "idle":
                return False
            self.status = "running"
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_posting, daemon=True)
            self._thread.start()
            return True

    def stop(self) -> None:
        if self.status in ("running", "login"):
            self.status = "stopping"
            self._stop_event.set()
            self.log("Đang gửi yêu cầu dừng...")

    def _launch_browser(self, playwright, use_installed_chrome: bool):
        PROFILE_DIR.mkdir(exist_ok=True)
        kwargs = {
            "user_data_dir": str(PROFILE_DIR),
            "headless": False,
            "viewport": {"width": 1280, "height": 850},
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        }
        if use_installed_chrome:
            kwargs["channel"] = "chrome"

        try:
            context = playwright.chromium.launch_persistent_context(**kwargs)
        except Exception:
            kwargs.pop("channel", None)
            context = playwright.chromium.launch_persistent_context(**kwargs)

        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        return context

    def _run_login(self) -> None:
        settings = db.get_settings()
        self.log("Đang mở Chrome để bạn đăng nhập Facebook...")
        try:
            with sync_playwright() as p:
                context = self._launch_browser(p, settings["use_installed_chrome"])
                page = context.pages[0] if context.pages else context.new_page()
                page.goto("https://www.facebook.com", wait_until="domcontentloaded")
                self.log("Hãy đăng nhập trên cửa sổ Chrome. Bấm 'Dừng' trên giao diện hoặc đóng cửa sổ Chrome khi xong.")
                while not self._stop_event.is_set() and len(context.pages) > 0:
                    time.sleep(1.0)
                try:
                    context.close()
                except Exception:
                    pass
            self.log("Đã lưu phiên đăng nhập Facebook.")
        except Exception as exc:
            self.log(f"Lỗi khi mở trình duyệt đăng nhập: {exc}")
        finally:
            self.status = "idle"

    def _sleep_interruptible(self, seconds: float) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            if self._stop_event.is_set():
                return False
            time.sleep(min(0.5, end - time.time()))
        return True

    def _load_images(self) -> list[str]:
        IMAGES_DIR.mkdir(exist_ok=True)
        return [
            str(p.resolve())
            for p in sorted(IMAGES_DIR.iterdir())
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        ]

    def _run_posting(self) -> None:
        settings = db.get_settings()
        groups = [g for g in db.list_groups() if g["enabled"]]
        posts = [p for p in db.list_posts() if p["enabled"]]
        images = self._load_images()

        if not groups:
            self.log("Không có nhóm nào đang bật. Vui lòng thêm hoặc bật ít nhất 1 nhóm.")
            self.status = "idle"
            return
        if not posts:
            self.log("Không có mẫu bài viết nào đang bật.")
            self.status = "idle"
            return

        groups = groups[: settings["max_groups_per_run"]]
        dry_run = settings["dry_run"]
        min_d = settings["min_delay_seconds"]
        max_d = max(min_d, settings["max_delay_seconds"])

        self.log(
            f"Bắt đầu: {len(groups)} nhóm | {len(posts)} mẫu bài | {len(images)} ảnh | dry_run={dry_run}"
        )

        try:
            with sync_playwright() as p:
                context = self._launch_browser(p, settings["use_installed_chrome"])
                page = context.pages[0] if context.pages else context.new_page()

                for idx, grp in enumerate(groups, start=1):
                    if self._stop_event.is_set():
                        self.log("Đã dừng theo yêu cầu.")
                        break

                    self.current_group = grp["url"]
                    self.progress = f"{idx}/{len(groups)}"
                    post = random.choice(posts)
                    self.log(f"[{self.progress}] Đang vào nhóm: {grp['url']}")

                    try:
                        ok, msg = self._post_single_group(
                            page, grp["url"], post["content"], images, dry_run
                        )
                        status_label = "dry_run" if (ok and dry_run) else ("success" if ok else "failed")
                        db.add_history(grp["url"], post["title"], status_label, msg)
                    except PlaywrightTimeoutError:
                        msg = "Quá thời gian tải trang"
                        self.log(f"  [!] {msg}")
                        db.add_history(grp["url"], post["title"], "failed", msg)
                    except RuntimeError as exc:
                        msg = str(exc)
                        self.log(f"  [CẢNH BÁO] {msg}")
                        db.add_history(grp["url"], post["title"], "checkpoint", msg)
                        break
                    except Exception as exc:
                        msg = str(exc)
                        self.log(f"  [!] Lỗi: {msg}")
                        db.add_history(grp["url"], post["title"], "failed", msg)

                    if idx < len(groups) and not self._stop_event.is_set():
                        wait_s = random.randint(min_d, max_d)
                        self.log(f"Nghỉ {wait_s} giây trước khi sang nhóm tiếp theo...")
                        if not self._sleep_interruptible(wait_s):
                            self.log("Đã dừng trong lúc chờ.")
                            break

                try:
                    context.close()
                except Exception:
                    pass
        except Exception as exc:
            self.log(f"Lỗi hệ thống Playwright: {exc}")
        finally:
            self.current_group = ""
            self.progress = "0/0"
            self.status = "idle"
            self.log("Phiên chạy đã kết thúc.")

    def _post_single_group(
        self, page, group_url: str, text: str, images: list[str], dry_run: bool
    ) -> tuple[bool, str]:
        page.goto(group_url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(random.uniform(3.5, 5.5))

        cur = page.url.lower()
        if "login" in cur or "checkpoint" in cur:
            raise RuntimeError("Phát hiện trang đăng nhập hoặc Checkpoint! Tự động dừng.")

        page.mouse.wheel(0, random.randint(250, 500))
        time.sleep(random.uniform(1.8, 3.2))
        page.mouse.wheel(0, -random.randint(250, 500))
        time.sleep(random.uniform(1.2, 2.0))

        # Mở khung soạn bài
        opened = False
        for loc in (
            page.get_by_role("button", name="Bạn viết gì đi..."),
            page.get_by_role("button", name="Write something..."),
            page.get_by_text("Bạn viết gì đi...", exact=False),
            page.get_by_text("Write something...", exact=False),
        ):
            try:
                if loc.first.is_visible(timeout=2500):
                    loc.first.click()
                    opened = True
                    break
            except Exception:
                continue

        if not opened:
            msg = "Không tìm thấy ô 'Bạn viết gì đi...' (chưa vào nhóm hoặc nhóm Mua bán)"
            self.log(f"  [!] {msg}")
            return False, msg

        time.sleep(random.uniform(1.2, 2.2))

        # Gõ nội dung
        typed = False
        for sel in (
            'div[role="dialog"] div[role="textbox"][contenteditable="true"]',
            'div[role="textbox"][contenteditable="true"]',
        ):
            box = page.locator(sel).last
            try:
                if box.is_visible(timeout=5000):
                    box.click()
                    time.sleep(0.6)
                    lines = text.splitlines()
                    for i, line in enumerate(lines):
                        if line:
                            page.keyboard.type(line, delay=random.randint(12, 35))
                        if i < len(lines) - 1:
                            page.keyboard.press("Shift+Enter")
                        time.sleep(0.15)
                    typed = True
                    break
            except Exception:
                continue

        if not typed:
            msg = "Không tìm thấy khung nhập văn bản"
            self.log(f"  [!] {msg}")
            return False, msg

        # Đính kèm ảnh
        if images:
            self.log(f"  Đang tải lên {len(images)} ảnh...")
            try:
                file_input = page.locator('div[role="dialog"] input[type="file"]').first
                if file_input.count() == 0:
                    for btn in (
                        page.locator('div[role="dialog"] [aria-label*="Ảnh/video"]'),
                        page.locator('div[role="dialog"] [aria-label*="Photo/video"]'),
                    ):
                        if btn.first.is_visible(timeout=2000):
                            btn.first.click()
                            time.sleep(1.2)
                            break
                    file_input = page.locator('div[role="dialog"] input[type="file"]').first
                file_input.set_input_files(images)
                time.sleep(random.uniform(2.5, 4.0))
            except Exception as exc:
                self.log(f"  [!] Lỗi đính kèm ảnh: {exc}")

        if dry_run:
            self.log("  [DRY RUN] Đã điền bài & ảnh xong (không bấm Đăng).")
            time.sleep(4.0)
            return True, "Chạy thử thành công"

        for btn in (
            page.locator('div[role="dialog"] div[role="button"][aria-label="Đăng"]'),
            page.locator('div[role="dialog"] div[role="button"][aria-label="Post"]'),
            page.locator('div[role="dialog"]').get_by_role("button", name="Đăng", exact=True),
            page.locator('div[role="dialog"]').get_by_role("button", name="Post", exact=True),
        ):
            try:
                if btn.first.is_visible(timeout=3000):
                    btn.first.click()
                    self.log("  [OK] Đã bấm nút Đăng bài!")
                    time.sleep(5.0)
                    return True, "Đăng bài thành công"
            except Exception:
                continue

        msg = "Không tìm thấy nút Đăng"
        self.log(f"  [!] {msg}")
        return False, msg


manager = PosterManager()
