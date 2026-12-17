# Kho ảnh tỉnh thành – TH17 TECH

Web tự tìm ảnh miễn phí bản quyền (Unsplash, Pixabay, Openverse, Pexels nếu có khóa) theo từ khóa, quét 15 phút/lần trên GitHub Actions (chạy 24/7, không cần bật máy).

## Dùng
1. Thêm danh sách từ khóa: tạo file `tu-khoa/<ten-tinh>.txt` (xem `tu-khoa/mau.txt`). Có thể dán thẳng bảng từ khóa kịch bản.
2. Chờ tối đa 15 phút (hoặc bấm Actions > Quet anh > Run workflow). Ảnh lưu ở `anh/<tinh>/<canh>/`, nguồn và giấy phép trong `nguon.json` cùng thư mục.
3. Ảnh bạn tự tìm: vào web, bấm "Tải ảnh lên" ở đúng cảnh (hoặc Add file > Upload files vào `anh/<tinh>/<canh>/`). Ảnh bạn tải lên được ưu tiên và cảnh đó dừng tìm. Tên file không được bắt đầu bằng 2 chữ số và dấu gạch (ví dụ `01-`).
4. Lấy ảnh dựng video: `python3 xuat.py <tinh> <thu-muc-ra> [t1]` -> `<canh>.jpg`, `credits.json`, `nguon-anh.md`.

## Quy tắc
- Chỉ ảnh có giấy phép dùng thương mại và chỉnh sửa; Openverse lọc `commercial,modification`, bỏ Wikimedia; bỏ Unsplash+.
- Không để khóa API trong repo. Khóa nằm trong Settings > Secrets and variables > Actions: `UNSPLASH_KEY`, `PIXABAY_KEY`, (tùy chọn) `PEXELS_KEY`.
- Một cảnh thử 4 lần không thêm được ảnh thì tạm dừng; sửa từ khóa là tự thử lại.
- Wikimedia (tối đa 2 ảnh/video) tải thủ công khi cần, không nằm trong quét tự động.
