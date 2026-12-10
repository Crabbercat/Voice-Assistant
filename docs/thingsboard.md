# Tích hợp và giám sát dữ liệu bằng ThingsBoard

ThingsBoard CE nhận telemetry từ backend FastAPI bằng HTTP. Khi bật tích hợp,
backend gửi trạng thái đèn, quạt, cửa và nhiệt độ/độ ẩm (nếu có) theo chu kỳ.
`THINGSBOARD_SAMPLE_DATA=true` tạo dữ liệu nhiệt độ/độ ẩm biến thiên để demo khi
không có cảm biến DHT; trạng thái thiết bị vẫn lấy từ backend.

## 1. Khởi chạy ThingsBoard

Cần Docker Desktop đang chạy. Từ thư mục gốc repository, khởi tạo ThingsBoard
cùng dữ liệu demo tích hợp sẵn:

```powershell
docker compose -f docker-compose.thingsboard.yml run --rm `
  -e INSTALL_TB=true -e LOAD_DEMO=true thingsboard-ce
```

Sau khi lệnh khởi tạo hoàn tất, chạy dịch vụ:

```powershell
docker compose -f docker-compose.thingsboard.yml up -d
docker compose -f docker-compose.thingsboard.yml logs -f thingsboard-ce
```

Mở `http://localhost:8080`. Tài khoản Tenant Administrator mặc định là
`tenant@thingsboard.org` / `tenant`; đổi mật khẩu trước khi sử dụng trên mạng
không tin cậy. Cấu hình này dành cho đồ án/demo đơn máy, dùng PostgreSQL và hàng
đợi in-memory; không dùng như cấu hình production.

## 2. Tạo thiết bị nhận dữ liệu

Đăng nhập tenant, mở **Entities → Devices → Add new device**, tạo thiết bị tên
`VietHome AI`. Mở thiết bị vừa tạo, vào **Details → Copy access token** để lấy
Device access token.

Tạo `backend\.env` nếu chưa có và điền:

```dotenv
THINGSBOARD_ENABLED=true
THINGSBOARD_URL=http://127.0.0.1:8080
THINGSBOARD_DEVICE_TOKEN=<device-access-token>
THINGSBOARD_INTERVAL_SECONDS=10
THINGSBOARD_SAMPLE_DATA=true
```

Không commit token vào Git. Nếu backend chạy trên máy khác, thay
`127.0.0.1` bằng IP LAN máy đang chạy ThingsBoard và chỉ cho phép kết nối trong
mạng tin cậy.

## 3. Gửi và xác nhận telemetry

Khởi động backend như thường lệ:

```powershell
pip install -r backend\requirements\development.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Trong **Entities → Devices → VietHome AI → Latest telemetry**, các key sẽ xuất
hiện sau lần gửi đầu tiên:

| Key | Ý nghĩa |
|---|---|
| `temperature_c`, `humidity_percent` | Cảm biến thật; hoặc số liệu mẫu dao động khi bật chế độ mẫu |
| `living_room_light_is_on`, `bedroom_light_is_on` | Trạng thái hai đèn |
| `fan_is_on`, `fan_speed_level`, `fan_speed_percent` | Trạng thái và tốc độ quạt |
| `door_is_open` | Trạng thái cửa |

Điều khiển thiết bị bằng API hoặc giao diện hiện có; ThingsBoard cập nhật trạng
thái ở chu kỳ kế tiếp. Để tắt dữ liệu mô phỏng khi dùng cảm biến thật, đặt
`THINGSBOARD_SAMPLE_DATA=false`. Đặt `THINGSBOARD_ENABLED=false` để dừng gửi
telemetry mà không ảnh hưởng chức năng backend.

## 4. Dashboard gợi ý

Trong **Dashboards**, tạo dashboard mới và thêm các widget từ thư viện widget:

- **Time-series line chart** cho `temperature_c` và `humidity_percent`.
- **Latest value / digital gauge** cho các key trạng thái bật/tắt và
  `door_is_open`.
- **Latest value / gauge** cho `fan_speed_percent` (0–100).

Chọn thiết bị `VietHome AI` làm datasource cho từng widget. Với giá trị Boolean,
có thể cấu hình label ON/OFF và màu tương ứng trong phần widget settings.

## Dừng dịch vụ

```powershell
docker compose -f docker-compose.thingsboard.yml down
```

Dữ liệu PostgreSQL được giữ trong Docker volume khi dừng bằng lệnh trên. Chỉ xóa
volume khi chủ động muốn xóa dữ liệu ThingsBoard.
