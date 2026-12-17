# Công cụ hỗ trợ đăng bài nhóm Facebook (Phòng trọ)

Công cụ sử dụng **Playwright** mở trình duyệt Chrome thật với profile riêng (`browser_profile/`) để đăng bài tự động lên các nhóm Facebook bạn đã tham gia, giúp hạn chế tối đa việc bị checkpoint.

## 1. Cài đặt (chỉ làm 1 lần)
Mở Terminal / PowerShell tại thư mục này và chạy:
```powershell
pip install -r requirements.txt
playwright install chromium
```

## 2. Đăng nhập Facebook lần đầu (chỉ làm 1 lần)
Chạy lệnh sau để mở cửa sổ Chrome riêng và đăng nhập nick Facebook của bạn:
```powershell
python main.py --login
```
Sau khi đăng nhập thành công (thấy bảng tin Facebook), quay lại cửa sổ Terminal và nhấn **Enter** để lưu phiên đăng nhập.

## 3. Chuẩn bị nội dung & nhóm
1. **`groups.txt`**: Dán link các nhóm phòng trọ vào (mỗi dòng 1 link).
2. **`posts.txt`**: Soạn sẵn 2–4 mẫu bài viết khác nhau, ngăn cách nhau bằng dòng `---` để tool tự xoay vòng, tránh spam trùng lặp.
3. **`images/`**: Chép các ảnh phòng trọ (`.jpg`, `.png`, `.webp`) vào thư mục này.

## 4. Chạy thử an toàn (Dry Run)
Mặc định trong `config.json`, `"dry_run": true` đang được bật:
- Tool sẽ mở nhóm, cuộn trang, điền chữ và tải ảnh lên **nhưng chưa bấm nút Đăng** để bạn kiểm tra xem mọi thứ có chạy đúng không.
```powershell
python main.py
```

## 5. Chạy đăng thật
Khi đã test ổn định, mở `config.json` và sửa `"dry_run": false`, sau đó chạy lại:
```powershell
python main.py
```

## Lưu ý an toàn
- Giữ `"min_delay_seconds": 120` và `"max_delay_seconds": 240` (nghỉ 2–4 phút giữa các nhóm).
- Không nên đăng quá 10 nhóm trong 1 lần chạy (`"max_groups_per_run": 10`).
- Nếu Facebook hiện yêu cầu xác minh (checkpoint), tool sẽ tự động dừng ngay để bảo vệ tài khoản.
