# Tích hợp và giám sát dữ liệu bằng ThingsBoard Cloud

Backend FastAPI gửi telemetry qua HTTPS tới ThingsBoard Cloud. Không cần cài
hoặc chạy ThingsBoard bằng Docker. `thingsboard.io` là trang dự án/tài liệu;
địa chỉ Cloud mặc định để đăng nhập và nhận telemetry là
[`https://thingsboard.cloud`](https://thingsboard.cloud).

Kết nối của backend dùng HTTP API và Device access token theo
[tài liệu HTTP API chính thức](https://thingsboard.io/docs/paas/reference/http-api/getting-connected/).

## 1. Tạo thiết bị Cloud

Đăng nhập ThingsBoard Cloud, mở **Entities → Devices → Add new device**, tạo
thiết bị tên `VietHome AI`. Mở thiết bị và chọn **Copy access token** để lấy
Device access token.

## 2. Cấu hình backend

Tạo `backend\.env` nếu chưa có và điền:

```dotenv
THINGSBOARD_ENABLED=true
THINGSBOARD_URL=https://thingsboard.cloud
THINGSBOARD_DEVICE_TOKEN=<device-access-token>
THINGSBOARD_INTERVAL_SECONDS=10
THINGSBOARD_SAMPLE_DATA=true
```

Nếu tenant của bạn cung cấp hostname Cloud riêng, dùng hostname đó cho
`THINGSBOARD_URL`. Không commit access token vào Git.

`THINGSBOARD_SAMPLE_DATA=true` tạo nhiệt độ/độ ẩm mô phỏng khi backend chưa đọc
được cảm biến, phù hợp để trình diễn. Khi sử dụng DHT11 thật, đặt
`THINGSBOARD_SAMPLE_DATA=false`; cảm biến cần chạy trên Raspberry Pi và có
driver/phần cứng được cấu hình đúng. Lưu ý `MOCK_HARDWARE=false` hiện bật GPIO
thật cho cả thiết bị chấp hành, không chỉ riêng cảm biến.

## 3. Khởi động và xác nhận dữ liệu

Khởi động backend như thường lệ:

```powershell
pip install -r backend\requirements\development.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Trong ThingsBoard Cloud, mở **Entities → Devices → VietHome AI → Latest
telemetry**. Các key xuất hiện sau lần gửi telemetry đầu tiên:

| Key | Ý nghĩa |
|---|---|
| `temperature_c`, `humidity_percent` | Cảm biến thật hoặc dữ liệu mẫu |
| `living_room_light_is_on`, `bedroom_light_is_on` | Trạng thái hai đèn |
| `fan_is_on`, `fan_speed_level`, `fan_speed_percent` | Trạng thái và tốc độ quạt |
| `door_is_open` | Trạng thái cửa |

Điều khiển thiết bị bằng API hoặc giao diện hiện có; ThingsBoard cập nhật trạng
thái ở chu kỳ kế tiếp. Đặt `THINGSBOARD_ENABLED=false` để dừng gửi telemetry mà
không ảnh hưởng chức năng backend.

## 4. Dashboard gợi ý

Trong **Dashboards**, tạo dashboard và thêm widget dùng thiết bị `VietHome AI`
làm datasource:

- **Time-series line chart** cho `temperature_c` và `humidity_percent`.
- **Latest value / digital gauge** cho các key trạng thái bật/tắt và
  `door_is_open`.
- **Latest value / gauge** cho `fan_speed_percent` (0–100).

Với giá trị Boolean, cấu hình label ON/OFF và màu tương ứng trong phần widget
settings.
