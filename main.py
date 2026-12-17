"""
Công cụ hỗ trợ tự động đăng bài lên nhóm Facebook bằng Playwright.
Sử dụng trình duyệt Chrome thật với profile riêng để hạn chế checkpoint.
"""

import argparse
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"
GROUPS_FILE = BASE_DIR / "groups.txt"
POSTS_FILE = BASE_DIR / "posts.txt"
IMAGES_DIR = BASE_DIR / "images"
PROFILE_DIR = BASE_DIR / "browser_profile"
LOG_FILE = BASE_DIR / "run_log.txt"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def log(message: str) -> None:
    """In log ra màn hình và lưu vào run_log.txt."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_config() -> dict:
    """Đọc cấu hình từ config.json."""
    with CONFIG_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_groups() -> list[str]:
    """Đọc danh sách link nhóm từ groups.txt."""
    if not GROUPS_FILE.exists():
        return []
    groups = []
    for raw_line in GROUPS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            groups.append(line)
    return groups


def load_post_variants() -> list[str]:
    """Đọc các mẫu bài viết từ posts.txt (ngăn cách bởi dòng '---')."""
    if not POSTS_FILE.exists():
        return []
    raw = POSTS_FILE.read_text(encoding="utf-8")
    variants = [part.strip() for part in raw.split("\n---\n") if part.strip()]
    return variants


def load_images() -> list[str]:
    """Lấy danh sách đường dẫn ảnh trong thư mục images/."""
    IMAGES_DIR.mkdir(exist_ok=True)
    files = [
        str(p.resolve())
        for p in sorted(IMAGES_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    return files


def human_sleep(min_s: float, max_s: float) -> None:
    """Ngủ một khoảng thời gian ngẫu nhiên."""
    time.sleep(random.uniform(min_s, max_s))


def launch_browser(playwright, use_installed_chrome: bool):
    """Khởi chạy trình duyệt với profile riêng và ẩn dấu vết automation."""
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
        # Dự phòng nếu máy không cài Google Chrome bản chuẩn
        kwargs.pop("channel", None)
        context = playwright.chromium.launch_persistent_context(**kwargs)

    context.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    return context


def run_login_mode(config: dict) -> None:
    """Mở Facebook để người dùng đăng nhập thủ công lần đầu."""
    log("Đang mở trình duyệt ở chế độ đăng nhập...")
    with sync_playwright() as p:
        context = launch_browser(p, config.get("use_installed_chrome", True))
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.facebook.com", wait_until="domcontentloaded")
        print("\n" + "=" * 60)
        print("HÃY ĐĂNG NHẬP FACEBOOK TRÊN CỬA SỔ TRÌNH DUYỆT VỪA MỞ.")
        print("Sau khi đăng nhập xong (đã thấy bảng tin), quay lại đây")
        input("và nhấn phím ENTER để lưu phiên đăng nhập và đóng trình duyệt...")
        print("=" * 60 + "\n")
        context.close()
    log("Đã lưu phiên đăng nhập vào thư mục browser_profile/.")


def open_composer(page) -> bool:
    """Tìm và bấm vào khung tạo bài viết trong nhóm."""
    composer_triggers = [
        page.get_by_role("button", name="Bạn viết gì đi..."),
        page.get_by_role("button", name="Write something..."),
        page.get_by_text("Bạn viết gì đi...", exact=False),
        page.get_by_text("Write something...", exact=False),
    ]
    for locator in composer_triggers:
        try:
            if locator.first.is_visible(timeout=2500):
                locator.first.click()
                return True
        except Exception:
            continue
    return False


def type_post_text(page, text: str) -> bool:
    """Nhập nội dung bài viết vào hộp thoại soạn thảo."""
    textbox_selectors = [
        'div[role="dialog"] div[role="textbox"][contenteditable="true"]',
        'div[role="textbox"][contenteditable="true"]',
    ]
    for sel in textbox_selectors:
        box = page.locator(sel).last
        try:
            if box.is_visible(timeout=5000):
                box.click()
                human_sleep(0.6, 1.2)
                # Gõ từng đoạn theo dòng để tự nhiên hơn
                lines = text.splitlines()
                for idx, line in enumerate(lines):
                    if line:
                        page.keyboard.type(line, delay=random.randint(15, 45))
                    if idx < len(lines) - 1:
                        page.keyboard.press("Shift+Enter")
                    human_sleep(0.15, 0.4)
                return True
        except Exception:
            continue
    return False


def attach_images(page, image_paths: list[str]) -> bool:
    """Đính kèm ảnh vào bài viết (nếu có)."""
    if not image_paths:
        return True

    # Tìm input[type="file"] trong dialog soạn bài
    file_input = page.locator('div[role="dialog"] input[type="file"]').first
    try:
        if file_input.count() == 0:
            # Thử bấm nút Ảnh/Video để hiện input file
            photo_btns = [
                page.locator('div[role="dialog"] [aria-label*="Ảnh/video"]'),
                page.locator('div[role="dialog"] [aria-label*="Photo/video"]'),
            ]
            for btn in photo_btns:
                if btn.first.is_visible(timeout=2000):
                    btn.first.click()
                    human_sleep(1.0, 1.8)
                    break
            file_input = page.locator('div[role="dialog"] input[type="file"]').first

        file_input.set_input_files(image_paths)
        human_sleep(2.5, 4.5)
        return True
    except Exception as exc:
        log(f"  [!] Không thể đính kèm ảnh: {exc}")
        return False


def click_post_button(page) -> bool:
    """Bấm nút Đăng / Post trong hộp thoại."""
    post_btns = [
        page.locator('div[role="dialog"] div[role="button"][aria-label="Đăng"]'),
        page.locator('div[role="dialog"] div[role="button"][aria-label="Post"]'),
        page.locator('div[role="dialog"]').get_by_role("button", name="Đăng", exact=True),
        page.locator('div[role="dialog"]').get_by_role("button", name="Post", exact=True),
    ]
    for btn in post_btns:
        try:
            if btn.first.is_visible(timeout=3000):
                btn.first.click()
                return True
        except Exception:
            continue
    return False


def post_to_group(page, group_url: str, text: str, images: list[str], dry_run: bool) -> bool:
    """Thực hiện quy trình vào 1 nhóm và đăng bài."""
    log(f"Đang mở nhóm: {group_url}")
    page.goto(group_url, wait_until="domcontentloaded", timeout=30000)
    human_sleep(3.5, 6.0)

    # Kiểm tra xem có bị đá ra trang login hoặc checkpoint không
    current_url = page.url.lower()
    if "login" in current_url or "checkpoint" in current_url:
        log("CẢNH BÁO: Phát hiện trang đăng nhập hoặc checkpoint! Dừng ngay để bảo vệ tài khoản.")
        raise RuntimeError("Checkpoint or login required")

    # Cuộn nhẹ trang như người dùng đang lướt xem nhóm
    page.mouse.wheel(0, random.randint(250, 500))
    human_sleep(2.0, 4.0)
    page.mouse.wheel(0, -random.randint(250, 500))
    human_sleep(1.5, 2.5)

    if not open_composer(page):
        log("  [!] Không tìm thấy ô 'Bạn viết gì đi...' (có thể chưa tham gia nhóm hoặc nhóm dạng Mua bán).")
        return False

    human_sleep(1.5, 2.5)
    if not type_post_text(page, text):
        log("  [!] Không tìm thấy khung nhập văn bản.")
        return False

    if images:
        log(f"  Đang tải lên {len(images)} ảnh...")
        attach_images(page, images)

    if dry_run:
        log("  [DRY RUN] Đã điền xong bài và ảnh. Không bấm nút Đăng (dry_run = true).")
        human_sleep(5.0, 8.0)
        return True

    if click_post_button(page):
        log("  [OK] Đã bấm nút Đăng bài!")
        human_sleep(5.0, 8.0)
        return True

    log("  [!] Không tìm thấy nút Đăng.")
    return False


def run_posting_mode(config: dict) -> None:
    """Chạy quy trình đăng bài qua danh sách các nhóm."""
    groups = load_groups()
    if not groups:
        log("Chưa có link nhóm nào trong groups.txt. Vui lòng thêm link nhóm trước.")
        return

    variants = load_post_variants()
    if not variants:
        log("Chưa có nội dung bài viết trong posts.txt.")
        return

    images = load_images()
    max_groups = config.get("max_groups_per_run", 10)
    groups = groups[:max_groups]

    dry_run = config.get("dry_run", True)
    min_delay = config.get("min_delay_seconds", 120)
    max_delay = config.get("max_delay_seconds", 240)

    log(f"Bắt đầu chạy: {len(groups)} nhóm | {len(variants)} mẫu bài | {len(images)} ảnh | dry_run={dry_run}")

    with sync_playwright() as p:
        context = launch_browser(p, config.get("use_installed_chrome", True))
        page = context.pages[0] if context.pages else context.new_page()

        for idx, group_url in enumerate(groups, start=1):
            post_text = random.choice(variants)
            log(f"--- Nhóm {idx}/{len(groups)} ---")
            try:
                post_to_group(page, group_url, post_text, images, dry_run)
            except PlaywrightTimeoutError:
                log(f"  [!] Quá thời gian tải trang: {group_url}")
            except RuntimeError:
                break
            except Exception as exc:
                log(f"  [!] Lỗi khi xử lý nhóm {group_url}: {exc}")

            if idx < len(groups):
                wait_sec = random.randint(min_delay, max_delay)
                log(f"Nghỉ {wait_sec} giây trước khi sang nhóm tiếp theo...")
                time.sleep(wait_sec)

        context.close()
    log("Hoàn tất phiên chạy.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto post Facebook Groups for room rentals")
    parser.add_argument(
        "--login",
        action="store_true",
        help="Mở trình duyệt để đăng nhập Facebook lần đầu",
    )
    args = parser.parse_args()

    config = load_config()
    if args.login:
        run_login_mode(config)
    else:
        run_posting_mode(config)


if __name__ == "__main__":
    main()
