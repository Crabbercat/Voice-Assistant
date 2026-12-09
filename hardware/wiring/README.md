# GPIO Wiring — VietHome-AI

Tài liệu đấu nối phần cứng cho hệ thống nhà thông minh VietHome-AI sử dụng Raspberry Pi 4 Model B.

## 1. Danh sách phần cứng

| STT | Thiết bị                            |   Số lượng | Chức năng                                    |
| --: | ------------------------------------- | ------------: | ---------------------------------------------- |
|   1 | Raspberry Pi 4 Model B                |             1 | Xử lý AI, FastAPI và điều khiển GPIO     |
|   2 | DHT11                                 |             1 | Đo nhiệt độ và độ ẩm                   |
|   3 | LED                                   |             2 | Mô phỏng đèn phòng khách và phòng ngủ |
|   4 | Điện trở 220–330 Ω               |             2 | Hạn dòng LED                                 |
|   5 | Servo 9g                              |             1 | Mô phỏng đóng/mở cửa                     |
|   6 | L298N                                 |             1 | Điều khiển động cơ DC                    |
|   7 | Động cơ DC/quạt                   |             1 | Mô phỏng quạt với ba cấp tốc độ        |
|   8 | Microphone USB                        |             1 | Thu âm câu lệnh tiếng Việt                |
|   9 | Nguồn điện phù hợp và dây nối | Theo nhu cầu | Cấp nguồn cho hệ thống                     |

## 2. Bảng GPIO tổng hợp

Source code sử dụng cách đánh số **BCM**, không phải số chân vật lý (BOARD).

| Thiết bị        | Tín hiệu            | GPIO (BCM) | Chân vật lý | Chức năng               |
| ----------------- | --------------------- | ---------: | -------------: | ------------------------- |
| DHT11             | DATA                  |          4 |              7 | Đọc cảm biến          |
| LED phòng khách | Anode qua điện trở |         18 |             12 | Bật/tắt đèn           |
| LED phòng ngủ   | Anode qua điện trở |         22 |             15 | Bật/tắt đèn ngủ      |
| Servo cửa        | Signal                |         27 |             13 | Điều khiển góc servo  |
| L298N             | ENB                   |         25 |             22 | PWM tốc độ quạt       |
| L298N             | IN3                   |         23 |             16 | Điều khiển chiều quay |
| L298N             | IN4                   |         24 |             18 | Điều khiển chiều quay |

### Các chân nguồn và GND trên Raspberry Pi

| Loại | Chân vật lý               |
| ----- | ---------------------------- |
| 3.3 V | 1, 17                        |
| 5 V   | 2, 4                         |
| GND   | 6, 9, 14, 20, 25, 30, 34, 39 |

> GPIO Raspberry Pi sử dụng logic 3.3 V. Không đưa điện áp 5 V hoặc điện áp nguồn động cơ vào chân GPIO tín hiệu.

## 3. Sơ đồ header GPIO 40 chân

Dấu `*` biểu thị chân tín hiệu đang được sử dụng trong dự án.

```text
                 Raspberry Pi 4 Model B

                    3.3V  1 [● ●]  2  5V
                  GPIO 2  3 [● ●]  4  5V
                  GPIO 3  5 [● ●]  6  GND
(blue)    DHT11 * GPIO 4  7 [● ●]  8  GPIO 14
             (black) GND  9 [● ●] 10  GPIO 15
                 GPIO 17 11 [● ●] 12  GPIO 18 * LED living (red)
(orange) Servo * GPIO 27 13 [● ●] 14  GND
(red)  LED bed * GPIO 22 15 [● ●] 16  GPIO 23 * IN3 (white)
                    3.3V 17 [● ●] 18  GPIO 24 * IN4 (grey)
                 GPIO 10 19 [● ●] 20  GND
                  GPIO 9 21 [● ●] 22  GPIO 25 * ENB (orange)
                 GPIO 11 23 [● ●] 24  GPIO 8
                     GND 25 [● ●] 26  GPIO 7
                  GPIO 0 27 [● ●] 28  GPIO 1
                  GPIO 5 29 [● ●] 30  GND
                  GPIO 6 31 [● ●] 32  GPIO 12
                 GPIO 13 33 [● ●] 34  GND
                 GPIO 19 35 [● ●] 36  GPIO 16
                 GPIO 26 37 [● ●] 38  GPIO 20
                     GND 39 [● ●] 40  GPIO 21
```

Xác định chân số 1 trên bo mạch trước khi đấu nối; sơ đồ trên biểu diễn thứ tự chân, không phải hướng đặt bo mạch trong mọi trường hợp.

## 4. Đấu nối DHT11

| Chân DHT11 | Raspberry Pi               |
| ----------- | -------------------------- |
| VCC         | 3.3 V — chân vật lý 1  |
| DATA / OUT  | GPIO 4 — chân vật lý 7 |
| GND         | GND — chân vật lý 9    |

- Với DHT11 loại cảm biến rời bốn chân, nối điện trở kéo lên 4.7–10 kΩ giữa DATA và 3.3 V nếu chưa có điện trở kéo lên.
- Với module ba chân, kiểm tra ký hiệu trên module vì thứ tự chân có thể khác nhau. Module thường có sẵn điện trở kéo lên.
- Đảm bảo module hỗ trợ nguồn 3.3 V. Không nối DATA có mức 5 V trực tiếp vào Pi.
- Thư viện đang sử dụng: `dht_pi`.

File điều khiển: [`backend/app/devices/mock_device.py`](../../backend/app/devices/mock_device.py).

```python
DHT_PIN = 4
```

## 5. Đấu nối đèn LED

### 5.1. Đèn phòng khách (`light`)

| Chân LED   | Kết nối                                      |
| ----------- | ---------------------------------------------- |
| Anode (+)   | GPIO 18 (chân 12) qua điện trở 220–330 Ω |
| Cathode (-) | GND (chân 14)                                 |

### 5.2. Đèn phòng ngủ (`light_bed`)

| Chân LED   | Kết nối                                      |
| ----------- | ---------------------------------------------- |
| Anode (+)   | GPIO 22 (chân 15) qua điện trở 220–330 Ω |
| Cathode (-) | GND (chân 20)                                 |

```text
GPIO 18 ---- [220–330 Ω] ---- LED phòng khách ---- GND
GPIO 22 ---- [220–330 Ω] ---- LED phòng ngủ  ---- GND
```

File điều khiển: [`backend/app/devices/mock_device.py`](../../backend/app/devices/mock_device.py).

```python
LED_PIN = 18
BED_LED_PIN = 22
```

Các chân trên chỉ dùng cho LED mô hình công suất thấp. Không nối bóng đèn điện lưới hoặc tải công suất lớn trực tiếp vào GPIO.

## 6. Đấu nối servo cửa

| Dây servo                         | Kết nối                                          |
| ---------------------------------- | -------------------------------------------------- |
| Signal (thường vàng/cam/trắng) | GPIO 27 — chân vật lý 13                       |
| VCC (thường đỏ)                | Nguồn ngoài 5 V ổn định, đủ dòng cho servo |
| GND (thường nâu/đen)           | GND nguồn ngoài và GND Raspberry Pi             |

```text
Raspberry Pi GPIO 27 ---------------- Signal servo
Nguồn ngoài +5 V -------------------- VCC servo
Nguồn ngoài GND ----+---------------- GND servo
                    +---------------- GND Raspberry Pi
```

Kiểm tra màu dây và điện áp định mức theo thông số servo thực tế. Nên cấp nguồn riêng cho servo để hạn chế sụt áp và nhiễu trên Raspberry Pi.

File điều khiển: [`backend/app/devices/servo_door.py`](../../backend/app/devices/servo_door.py).

```python
SERVO_PIN = 27
DOOR_OPEN_ANGLE = 100
DOOR_CLOSE_ANGLE = 0
```

| Trạng thái | Góc theo source code |
| ------------ | --------------------: |
| Đóng cửa  |                   0° |
| Mở cửa     |                 100° |

Góc thực tế cần được hiệu chỉnh theo cơ cấu cơ khí để tránh servo bị kẹt. Đây là cửa mô hình, không phải hệ thống khóa cửa bảo mật.

## 7. Đấu nối quạt DC qua L298N

Dự án sử dụng kênh B của L298N.

### 7.1. Tín hiệu điều khiển

| Chân L298N | Raspberry Pi | Chân vật lý |
| ----------- | ------------ | -------------: |
| ENB         | GPIO 25      |             22 |
| IN3         | GPIO 23      |             16 |
| IN4         | GPIO 24      |             18 |
| GND         | GND          |             25 |

**Tháo jumper ENB trước khi nối GPIO 25** để điều khiển tốc độ bằng PWM. Không nhầm jumper ENB với jumper ổn áp 5 V của module.

### 7.2. Động cơ và nguồn

| Cổng L298N            | Kết nối                                                                                  |
| ---------------------- | ------------------------------------------------------------------------------------------ |
| OUT3                   | Một dây động cơ DC                                                                    |
| OUT4                   | Dây còn lại của động cơ DC                                                          |
| VS (thường ghi +12V) | Cực dương nguồn động cơ phù hợp với điện áp định mức của motor và driver |
| GND                    | Cực âm nguồn động cơ và GND Raspberry Pi                                            |
| 5V                     | Cấu hình theo jumper ổn áp và tài liệu của module L298N cụ thể                   |

```text
Raspberry Pi GPIO 25 ---------------- ENB
Raspberry Pi GPIO 23 ---------------- IN3
Raspberry Pi GPIO 24 ---------------- IN4
Raspberry Pi GND ----------------+--- GND L298N
                                 |
Nguồn motor (-) -----------------+
Nguồn motor (+) --------------------- VS L298N
                                      OUT3 ---- Motor DC ---- OUT4
```

- Không cấp nguồn động cơ trực tiếp từ GPIO hoặc chân nguồn của Pi.
- Không nối cổng 5 V của L298N vào Raspberry Pi khi chưa xác định rõ cổng đó đang là đầu vào hay đầu ra của ổn áp.
- Nguồn động cơ và Pi phải có GND chung để tín hiệu điều khiển có cùng mức tham chiếu.
- Chọn nguồn theo thông số động cơ, dòng khởi động và giới hạn nhiệt của L298N; không mặc định mọi động cơ đều dùng nguồn 12 V.

File điều khiển: [`backend/app/devices/l298n_fan.py`](../../backend/app/devices/l298n_fan.py).

```python
ENB_PIN = 25
IN3_PIN = 23
IN4_PIN = 24
PWM_FREQUENCY = 1000

SPEED_LEVELS = {
    0: 0.00,
    1: 0.55,
    2: 0.75,
    3: 1.00,
}
```

| Cấp độ | PWM duty cycle | Trạng thái |
| --------: | -------------: | ------------ |
|         0 |             0% | Tắt         |
|         1 |            55% | Thấp        |
|         2 |            75% | Trung bình  |
|         3 |           100% | Cao          |

Các tỷ lệ trên là duty cycle PWM, không phải tốc độ RPM đo được của động cơ.

## 8. Microphone USB và TTS

Microphone USB kết nối vào cổng USB của Raspberry Pi, không sử dụng GPIO.

Kiểm tra danh sách thiết bị âm thanh:

```bash
python -m sounddevice
```

Cập nhật `SMART_VOICE_MIC_DEVICE` trong `backend/.env` theo thiết bị đầu vào thực tế. Chỉ số microphone có thể thay đổi khi cắm/rút thiết bị hoặc khởi động lại.

Loa phục vụ TTS có thể kết nối qua jack 3.5 mm, USB Audio hoặc HDMI. TTS neural và cơ chế phản hồi giọng nói của Smart Voice vẫn là phần phát triển tiếp theo.

## 9. Kiểm thử sau khi đấu nối

Tắt nguồn trước khi thay đổi dây. Kiểm tra cực nguồn, GND chung, điện trở LED và jumper ENB trước khi cấp điện.

Từ thư mục gốc project:

```bash
source .venv/bin/activate

MOCK_HARDWARE=false \
SMART_VOICE_AUTO_START=false \
VOICE_AUTO_START=false \
VOICE_RESPONSE_ENABLED=false \
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Các lệnh dưới đây thực hiện ở terminal khác. Chỉ thử trên mô hình đã đấu nối an toàn và có người giám sát.

### 9.1. Cảm biến và trạng thái thiết bị

```bash
curl -fsS http://127.0.0.1:8000/dashboard | python -m json.tool
```

### 9.2. Đèn phòng khách

```bash
curl -fsS -X POST http://127.0.0.1:8000/devices/light/state \
  -H 'Content-Type: application/json' -d '{"is_on":true}'

curl -fsS -X POST http://127.0.0.1:8000/devices/light/state \
  -H 'Content-Type: application/json' -d '{"is_on":false}'
```

### 9.3. Đèn phòng ngủ

```bash
curl -fsS -X POST http://127.0.0.1:8000/devices/light_bed/state \
  -H 'Content-Type: application/json' -d '{"is_on":true}'

curl -fsS -X POST http://127.0.0.1:8000/devices/light_bed/state \
  -H 'Content-Type: application/json' -d '{"is_on":false}'
```

### 9.4. Quạt DC

```bash
curl -fsS -X POST http://127.0.0.1:8000/devices/fan/speed \
  -H 'Content-Type: application/json' -d '{"level":1}'

curl -fsS http://127.0.0.1:8000/devices/fan/speed

curl -fsS -X POST http://127.0.0.1:8000/devices/fan/speed \
  -H 'Content-Type: application/json' -d '{"level":0}'
```

Kiểm tra quạt ở cấp thấp trước, sau đó mới thử các cấp 2 và 3. Không vận hành động cơ bị kẹt hoặc driver quá nóng.

### 9.5. Servo cửa mô hình

Chỉ thử khi cơ cấu cửa di chuyển tự do, không có vật cản:

```bash
curl -fsS -X POST http://127.0.0.1:8000/devices/door/state \
  -H 'Content-Type: application/json' -d '{"is_on":true}'

curl -fsS -X POST http://127.0.0.1:8000/devices/door/state \
  -H 'Content-Type: application/json' -d '{"is_on":false}'
```

Sau khi kiểm thử phần cứng, mới bật Smart Voice theo hướng dẫn trong [README chính](../../README.md). Giữ `SMART_VOICE_FUSION_MODE=strict` và thử `SMART_VOICE_DRY_RUN=true` trước khi cho phép tự động thực thi trên phần cứng thật.

## 10. Đối chiếu source code

| Thành phần             | File nguồn                                                   |
| ------------------------ | ------------------------------------------------------------- |
| DHT11 và hai LED        | [`mock_device.py`](../../backend/app/devices/mock_device.py) |
| L298N và PWM            | [`l298n_fan.py`](../../backend/app/devices/l298n_fan.py)     |
| Servo cửa               | [`servo_door.py`](../../backend/app/devices/servo_door.py)   |
| Cấu hình môi trường | [`.env.example`](../../backend/.env.example)                 |
| Hướng dẫn cài đặt  | [`README.md`](../../README.md)                               |

Các chân tín hiệu BCM, cấp PWM và góc servo trong tài liệu được đối chiếu với source code tại commit `5326a3873f99bbfa45e0e1e20b0e244c674fdfc2`. Các lựa chọn chân nguồn/GND, điện trở và nguồn ngoài là hướng dẫn đấu nối đề xuất, cần kiểm tra với linh kiện thực tế.

Lưu ý: `hardware/configs/devices.example.json` ở commit trên còn khai báo GPIO 17 cho đèn phòng khách. GPIO thực tế trong code điều khiển là GPIO 18; không sử dụng giá trị mẫu cũ để đấu nối.

Khi thay đổi GPIO trong source code, cần cập nhật đồng thời tài liệu này để tránh sai lệch giữa phần cứng và phần mềm.
