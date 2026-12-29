# SmartCane • Biên bản kiểm tra trên máy

| Hạng mục | Kết quả |
|---|---|
| ESP32-S3 | Biên dịch đạt. Arduino ESP32 3.3.12, USB CDC bật, 4 MB, Huge APP. Chương trình 678.001 byte và biến toàn cục 30.512 byte. |
| Thư viện | ArduinoJson 7.4.3, TinyGPSPlus 1.0.3, Pololu VL53L1X 1.3.1, BLE đi kèm core ESP32. |
| logic.h | Chạy bằng g++ trên laptop. Đạt kiểm tra vùng khoảng cách, độ trễ ngưỡng, mất mẫu, hồi phục, nhấn ngắn, giữ, hủy, phát SOS một lần, tràn bộ đếm thời gian. |
| Android | Đã biên dịch mã Java với SDK 35, đóng gói DEX, kiểm tra chữ ký APK v3 và manifest. Android tối thiểu 10, API 29. Chưa chạy trên điện thoại. |
| Máy chủ | 12 bài kiểm thử đạt về chọn vị trí, mất BLE, dữ liệu cũ, cảnh báo pin, khởi động lại, trùng tin, kiểm tra quyền, Telegram giả lập, web và Blynk mapping. |
| MQTT | Đã chạy broker thật trên 127.0.0.1 với hai client Python và dữ liệu giả. Nhận telemetry, pin yếu, lưu SOS, phản hồi stored, ACK từ web, gửi lại ACK khi lặp sự kiện. Không thử TLS Internet trong bài này. |
| Dashboard | Kiểm tra JavaScript mô phỏng giao diện với 6 tình huống. Cần thử trình duyệt trên điện thoại thật. |

**Giới hạn.** Chưa nạp firmware mới lên gậy, chưa thử BLE vật lý, GPS ngoài trời, đo pin thực, cài APK, gửi tới Telegram thật, MQTT từ Internet hay đồng bộ với template Blynk của nhóm. Không có khóa hoặc tài khoản được điền sẵn. Kết quả trên không chứng minh độ tin cậy trong tình huống khẩn cấp.

## Chạy kiểm tra lại

Trong PowerShell ở thư mục đã giải nén, dùng Python 3.12. Các lệnh cài thư viện cần Internet. Các bài kiểm thử không lấy thông tin cá nhân và không gửi cảnh báo thật.

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt amqtt==0.12.2
.\.venv\Scripts\python.exe -X utf8 test_system.py
.\.venv\Scripts\python.exe -X utf8 test_mqtt.py
```

Kỳ vọng `Ran 12 tests`, `OK` và `PASS MQTT localhost`. Một bài cố tình tạo lỗi Telegram để kiểm tra cơ chế thử lại nên sẽ có dòng báo chưa gửi được.

Với máy có g++, chạy từ thư mục gốc của bộ mã.

```powershell
g++ -std=c++14 tests/firmware.cpp -o test_logic.exe
.\test_logic.exe
```

Khi thử với gậy thật, lần lượt kiểm tra BLE, web, Telegram rồi mới bật Blynk. Kiểm tra cả bước thả và nhấn lại để hủy. Chỉ nhờ người thân xác nhận khi họ đã biết đây là thử nghiệm.

## Nhật ký nghiệm thu thực tế

| Thử nghiệm | Mốc thời gian / kết quả / ghi chú |
|---|---|
| Đọc khoảng cách và rung đúng vùng, tự phục hồi cảm biến | Chưa thử |
| BLE vẫn cập nhật khi khóa màn hình 10 phút | Chưa thử |
| So tọa độ GPS gậy với điện thoại ngoài trời | Chưa thử |
| Mất GPS gậy, nguồn đổi sang phone | Chưa thử |
| Pin ADC so với đồng hồ, pin yếu và khôi phục | Chưa thử |
| SOS → lưu trên máy chủ → web xác nhận → ACK về gậy | Chưa thử |
| SOS → Telegram → người thân xác nhận → ACK về gậy | Chưa thử |
| Mất mạng rồi kết nối lại, khởi động lại gậy khi còn SOS | Chưa thử |
| Đối chiếu Datastream và dữ liệu hiển thị trên Blynk | Chưa thử |

## Thành phần bên thứ ba

Android sử dụng [Eclipse Paho Java 1.2.5](https://github.com/eclipse-paho/paho.mqtt.java/tree/v1.2.5) và [Gradle Wrapper 8.9](https://github.com/gradle/gradle/tree/v8.9.0). Python sử dụng [Paho MQTT](https://github.com/eclipse-paho/paho.mqtt.python), [Flask](https://flask.palletsprojects.com/), [Waitress](https://docs.pylonsproject.org/projects/waitress/) và [aMQTT](https://amqtt.readthedocs.io/) cho kiểm thử cục bộ. Mã và giấy phép của từng dự án có tại các liên kết tương ứng.
