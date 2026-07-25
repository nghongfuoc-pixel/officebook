# Office Booking — Hệ thống đặt phòng họp nội bộ

Ứng dụng web nội bộ với **backend thật (Flask) + cơ sở dữ liệu SQLite**, gồm 3 trang chính:

- **Trang chủ** (`/`) — giới thiệu hệ thống, số liệu tổng quan (tổng số phòng, số lượt đặt hôm nay/tuần này).
- **Danh sách phòng** (`/rooms`) — toàn bộ phòng họp dạng thẻ (tên, tầng, sức chứa, thiết bị, trạng thái), kiểm tra phòng trống theo khung giờ (không cần tải lại trang), thêm/sửa phòng, chuyển trạng thái hoạt động ⇄ bảo trì.
- **Lịch sử đặt phòng** (`/bookings`) — bảng đầy đủ các lượt đặt, lọc theo phòng/ngày/trạng thái, đặt phòng mới, sửa hoặc hủy lượt đặt đã có.

## Kiến trúc

- **Backend**: Python + Flask, render giao diện bằng Jinja2 (server-side rendering), có 1 API JSON nhỏ (`/api/available-rooms`) phục vụ tính năng kiểm tra phòng trống tức thời.
- **Cơ sở dữ liệu**: SQLite (`office_booking.sqlite`, tự sinh ra khi chạy lần đầu), gồm 5 bảng `floor`, `room`, `equipment`, `room_equipment`, `booking` — xem cấu trúc chi tiết trong [backend/schema.sql](backend/schema.sql).
- **Dữ liệu khởi tạo (seed)**: Lần chạy đầu tiên, ứng dụng tự động đọc `data/rooms.json` và `data/bookings.json`, nạp toàn bộ vào SQLite. **Hai file JSON gốc không bị chỉnh sửa** — chỉ được đọc một lần duy nhất để khởi tạo dữ liệu ban đầu. Từ đó về sau, mọi thao tác xem/thêm/sửa/hủy đều làm việc trực tiếp trên SQLite.
- Không gọi API bên ngoài, không cần internet để chạy.

## Cách chạy project

### 1. Cài đặt thư viện

```bash
pip install -r requirements.txt
```

### 2. Khởi động server

```bash
python backend/app.py
```

Mở trình duyệt tại: http://127.0.0.1:5000

Lần chạy đầu tiên, file `office_booking.sqlite` sẽ tự được tạo ra ở thư mục gốc và nạp sẵn dữ liệu từ `data/rooms.json`, `data/bookings.json`.

### Muốn tạo lại dữ liệu từ đầu?

Xóa file `office_booking.sqlite` rồi chạy lại `python backend/app.py` — dữ liệu sẽ được nạp lại từ 2 file JSON gốc (mọi thay đổi đã thêm qua giao diện sẽ mất, chỉ dùng khi muốn reset).

## Deploy lên Render

⚠️ **Lưu ý quan trọng về dữ liệu**: gói Render Free **không có ổ đĩa bền vững (persistent disk)**. Mỗi khi service bị "ngủ" rồi thức dậy (sau ~15 phút không có ai truy cập) hoặc mỗi khi bạn deploy lại code, ổ đĩa sẽ về trạng thái trống và ứng dụng tự seed lại đúng 6 phòng/10 lượt đặt gốc từ `data/*.json` — **mọi phòng/lượt đặt được thêm qua giao diện sau đó sẽ mất**. Đây là lựa chọn đã chốt để dùng bản Free miễn phí; nếu sau này cần giữ dữ liệu lâu dài, cần nâng cấp lên gói có Persistent Disk hoặc chuyển sang PostgreSQL.

Project đã có sẵn các file cấu hình cần thiết: [Procfile](Procfile), [render.yaml](render.yaml), và `gunicorn` trong `requirements.txt`.

### Các bước deploy

1. **Đẩy code lên GitHub** (Render deploy từ Git repository):
   ```bash
   git init
   git add .
   git commit -m "Initial commit"
   ```
   Tạo một repository mới trên GitHub (trống, không kèm README), rồi:
   ```bash
   git remote add origin <URL-repo-github-cua-ban>
   git branch -M main
   git push -u origin main
   ```

2. **Tạo service trên Render**:
   - Đăng nhập [render.com](https://render.com), chọn **New +** → **Blueprint**, trỏ tới repository vừa push — Render sẽ tự đọc `render.yaml` và cấu hình sẵn (build command, start command, gói Free, biến `SECRET_KEY` tự sinh).
   - Hoặc làm thủ công: **New +** → **Web Service** → chọn repo → Environment: `Python 3` → Build Command: `pip install -r requirements.txt` → Start Command: `gunicorn backend.app:app --bind 0.0.0.0:$PORT` → Instance Type: `Free`.

3. Chờ Render build xong (vài phút), Render sẽ cấp một URL dạng `https://office-booking-xxxx.onrender.com`.

### Lưu ý khác

- Lần request đầu tiên sau khi service "ngủ" có thể mất 30–60 giây để khởi động lại (đặc điểm chung của gói Free trên Render), không phải lỗi ứng dụng.
- Không cần cấu hình biến môi trường nào bắt buộc; `SECRET_KEY` nếu không đặt sẽ dùng giá trị mặc định cho dev — nên để Render tự sinh giá trị ngẫu nhiên như trong `render.yaml`.

## Cấu trúc thư mục

```
Office Booking/
├── data/
│   ├── rooms.json         # Dữ liệu phòng họp gốc — chỉ đọc để seed, không chỉnh sửa
│   └── bookings.json      # Dữ liệu lịch sử đặt phòng gốc — chỉ đọc để seed, không chỉnh sửa
├── images/                 # Ảnh phòng họp có sẵn
├── backend/
│   ├── app.py               # Flask app: toàn bộ route/API
│   ├── db.py                 # Kết nối SQLite, truy vấn, validate, seed dữ liệu
│   └── schema.sql             # Cấu trúc 5 bảng SQLite
├── templates/                # Giao diện Jinja2
│   ├── base.html               # Khung chung: navbar, flash message, footer
│   ├── home.html                # Trang chủ
│   ├── rooms.html                # Danh sách phòng + kiểm tra phòng trống
│   ├── room_form.html             # Form thêm/sửa phòng
│   ├── bookings.html               # Lịch sử đặt phòng + bộ lọc
│   ├── booking_form.html            # Form đặt phòng mới / sửa lượt đặt
│   └── error.html                    # Trang lỗi thân thiện (404/500)
├── static/
│   ├── css/style.css           # Style dùng chung
│   └── js/availability.js       # Kiểm tra phòng trống bằng AJAX (không tải lại trang)
├── office_booking.sqlite      # Cơ sở dữ liệu (tự sinh khi chạy lần đầu, không commit)
├── Procfile                   # Lệnh khởi động cho Render (gunicorn)
├── render.yaml                # Cấu hình Render Blueprint
├── requirements.txt
└── README.md
```

## Ghi chú

- `rooms.json` có trường `image` trỏ tới file chưa tồn tại trong `images/` (vd: `room-sen.jpg`). Ảnh thật có sẵn được đặt tên khác (vd: `phong hop sen.jpg`). Ứng dụng ánh xạ theo mã phòng trong `backend/app.py` (`ROOM_IMAGE_OVERRIDES`) để hiển thị đúng ảnh có sẵn mà không sửa dữ liệu gốc; phòng nào không có ảnh khớp (kể cả phòng mới tạo) sẽ hiển thị ô placeholder chữ cái đầu tên phòng.
- Kiểm tra phòng trống luôn loại các phòng có trạng thái "Đang bảo trì", cộng thêm các phòng có lượt đặt (trạng thái "Đã xác nhận") trùng khung giờ trong ngày được chọn.
- Hủy lượt đặt là **hủy mềm** (đổi trạng thái sang "Đã hủy", không xóa khỏi lịch sử) để vẫn tra cứu lại được.
- Toàn bộ lỗi (trùng lịch, thiếu thông tin, dữ liệu không hợp lệ...) đều hiển thị thông báo tiếng Việt rõ ràng, không lộ lỗi kỹ thuật/traceback ra giao diện.
