# SmartCane • Cài đặt và kiểm thử

**Bắt đầu bằng [dashboard mẫu](server/dashboard.html).** Mở trực tiếp tệp này trên laptop và chọn thử 6 tình huống. Các nút ở bản mẫu chỉ thay đổi dữ liệu thử. Không cần cài đặt để xem thử.

**Bản thử nghiệm cho một gậy.** Gậy vẫn đo vật cản và rung khi mất mạng. Để gửi SOS đi xa, gậy cần kết nối Bluetooth với điện thoại Android đang chạy ứng dụng. Điện thoại cần Internet, broker MQTT và máy chủ nhận tin phải hoạt động. Hãy có phương án gọi trợ giúp độc lập.

> **Trước khi nạp** — Bạn đã đo thấy mạch tăng áp lên 5,6 V khi có tải. Chưa dùng lại nguồn đó. Tắt và cách ly đường tăng áp khỏi ESP, chỉ thử bằng USB. Ngắt nguồn trước khi thay dây. Nếu bo nóng bất thường thì ngừng cấp nguồn. Không đưa 5 V vào GPIO và không nối pin trực tiếp vào GPIO4. Nếu chưa cách ly được nguồn, chỉ thử phần mềm.

## 1. Gậy và điện thoại trao đổi gì?

| Chặng | Chức năng |
|---|---|
| ESP32-S3 → Bluetooth LE | Đo khoảng cách, điều khiển rung, nút SOS, pin gậy, GPS và số vệ tinh. |
| Android → MQTT qua TLS | Đọc gậy khoảng mỗi giây, gửi dữ liệu mỗi 5 giây. Khi được cho phép, gửi thêm mẫu vị trí điện thoại để dự phòng. |
| Máy chủ Python → web | Chọn nguồn vị trí, lưu SQLite, cho người thân xem lịch sử, tải CSV và xác nhận SOS. |
| Máy chủ → Telegram | Gửi SOS kèm vị trí nếu có, báo pin yếu và trả lời lệnh `/vitri`. |
| Máy chủ → Blynk | Tùy chọn. Cần ghép đúng Datastream của nhóm. |
| Người thân → gậy | Bấm xác nhận trên web hoặc Telegram. Máy chủ chuyển mã sự kiện qua MQTT, Android trả xác nhận qua BLE. |

Bộ này dùng máy chủ Python kế thừa cách xử lý MQTT và SQLite của dự án. Không cần chạy Node-RED hay hai chương trình Python cũ cùng lúc. Điện thoại đóng vai trò cầu nối, ESP không cần mật khẩu Wi-Fi.

## 2. Nạp firmware và thử BLE riêng

1. Mở [SmartCane.ino](SmartCane/SmartCane.ino) trong Arduino IDE. Giữ `Link.h`, `config.h` và `logic.h` cùng thư mục. Mở đúng bản trong **SmartCane_IoT**, tránh nạp nhầm bản thử xuất HIGH tất cả các chân.
2. Chọn **ESP32S3 Dev Module**, **USB CDC On Boot → Enabled**. Bản đã kiểm tra dùng esp32 của Espressif 3.3.12, Flash Size 4 MB và Partition Scheme Huge APP. Chỉ chọn dung lượng khớp với bo. Cài TinyGPSPlus của Mikal Hart, VL53L1X của Pololu và ArduinoJson 7. BLE đã có trong gói ESP32.
3. Chọn cổng xuất hiện khi cắm USB, bấm Verify rồi Upload. Mở Serial Monitor **115200 baud**, chế độ **New Line**. Nếu màn hình trống, kiểm tra lại cổng sau khi nạp và bấm RESET một lần.
4. Lần lượt gửi `tof`, `gps`, `status`, `pair`. Lệnh cuối trả về `BLE MAC=… KEY=…`. Chép riêng địa chỉ và 32 ký tự khóa. Không gửi ảnh chứa KEY cho người khác. Khi xóa toàn bộ flash sẽ phải lấy lại khóa.
5. Chuyển [SmartCane-test.apk](SmartCane-test.apk) sang Android 10 trở lên, cài bản thử rồi mở **SmartCane**. Đây là bản ký thử ở máy, chưa phát hành qua Play Store. Nếu cần cấp quyền cài từ nguồn này, chỉ cấp cho trình mở tệp trong lúc cài rồi tắt lại.
6. Bật Bluetooth. Điền MAC và khóa vào hai ô đầu. Để trống phần MQTT. Bấm **Bắt đầu kết nối**, cho phép Thiết bị ở gần và thông báo. Không cần ghép thủ công trong mục Bluetooth của hệ điều hành.
7. Đợi **BLE đã nối** và số mm thay đổi khi di chuyển vật cản. Trong bước này chỉ nhấn ngắn hoặc thử hủy SOS. Nếu giữ đủ lâu và không hủy, gậy lưu yêu cầu để truyền khi có mạng trở lại.
8. Muốn kiểm tra định vị Android, bấm **Dừng chia sẻ**, bật Vị trí trên điện thoại, tích ô dự phòng và bắt đầu lại khi ứng dụng đang mở. Cho phép vị trí chính xác trong khi sử dụng. Android có thể lấy vị trí từ GPS, mạng hoặc nhà cung cấp vị trí hợp nhất nếu máy hỗ trợ.

Trên Android, đóng cưỡng bức ứng dụng hoặc quản lý pin của hãng có thể làm ngừng dịch vụ. Kiểm tra khi khóa màn hình 5–10 phút. Sau khi khởi động lại điện thoại, mở ứng dụng, nhập lại khóa và mật khẩu, rồi bấm bắt đầu. Xem [dịch vụ chạy nền Android](https://developer.android.com/develop/background-work/services/fgs/service-types) và [Bluetooth chạy nền](https://developer.android.com/develop/connectivity/bluetooth/ble/background).

## 3. Tạo kết nối MQTT riêng

Có thể dùng [HiveMQ Cloud](https://docs.hivemq.com/hivemq-cloud/quick-start-guide.html) hoặc broker riêng có chứng chỉ TLS hợp lệ. Tạo một cụm riêng, lấy hostname và tạo hai tài khoản. Không dùng broker công cộng cho dữ liệu vị trí. Trong app chỉ nhập tên miền, bỏ phần giao thức và số cổng. App dùng TLS cổng 8883.

| Đuôi topic sau `cane/cane-demo-01/` | Điện thoại | Máy chủ | QoS |
|---|---|---|---|
| `telemetry` | Gửi | Đọc | 0 |
| `event/sos` | Gửi | Đọc | 1 |
| `event/stored` | Đọc | Gửi | 1 |
| `event/ack` | Đọc | Gửi | 1 |

Cấp quyền theo bảng nếu broker cho tùy chỉnh. Tắt retain cho cả bốn topic. Mỗi thiết bị cần định danh riêng khi mở rộng. Bản này dùng cố định `cane-demo-01` cho một gậy và một điện thoại, không khởi chạy hai gateway cùng ID.

## 4. Chạy máy chủ và xem web thật

1. Giải nén cả bộ vào thư mục riêng. Máy Windows cần Python 3.12 có trong PATH. Bấm đúp **CHAY_MAY_CHU.bat**. Lần đầu chương trình tạo môi trường Python trong thư mục server và tải thư viện từ PyPI.
2. Nhập hostname và tài khoản MQTT **của máy chủ**. Khi gõ mật khẩu màn hình không hiện ký tự. Gõ `n` ở bước Telegram để thử web trước. Cấu hình được lưu vào `server/settings.json`. Giữ bí mật tệp này.
3. Đợi dòng **Máy chủ đã đăng ký MQTT**. Mở [http://127.0.0.1:8080](http://127.0.0.1:8080) trên laptop rồi nhập giá trị `web_password` trong settings.json. Giữ cửa sổ máy chủ mở. Mở dashboard.html trực tiếp chỉ xem được bản mẫu.
4. Trong app Android, **Dừng chia sẻ** rồi điền hostname, tài khoản và mật khẩu **của điện thoại**. Bấm bắt đầu. Chờ **MQTT đã nối**. Trong khoảng 5–15 giây, web cần hiện điện thoại có mạng và gậy đã kết nối.
5. Để xem web thật từ điện thoại người thân, có thể cài Tailscale trên laptop và điện thoại, cho hai thiết bị vào mạng riêng được phép rồi chạy `tailscale serve --bg 8080` trên laptop. Mở địa chỉ HTTPS mà lệnh trả về trên điện thoại và đăng nhập. Không dùng localhost của điện thoại. Không mở thẳng cổng 8080 ra Internet. Xem [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve).
6. Nếu laptop ngủ hoặc tắt, cảnh báo và web sẽ gián đoạn. Với bản dùng liên tục, chuyển thư mục server và cấu hình riêng sang máy luôn chạy, để SQLite trên ổ bền vững. Không chạy hai tiến trình cùng lúc với một bot và một client ID.

Trên Linux hoặc macOS, tạo môi trường Python riêng, vào `server`, chạy `python -m pip install -r requirements.txt`, `python setup_local.py`, rồi `python server.py`. Đổi cấu hình trong settings.json khi đã dừng dịch vụ. Khởi động lại để áp dụng.

## 5. Telegram cho người thân

1. Mở [@BotFather](https://t.me/BotFather), tạo bot riêng bằng `/newbot`. Chỉ giữ token trên máy chủ. Không gửi token qua chat hoặc đưa vào firmware.
2. Dừng máy chủ bằng Ctrl+C. Trong thư mục server, mở PowerShell và chạy `python telegram_setup.py`. Nhập token ở ô ẩn. Nếu ghép ngay khi chạy lần đầu, chọn `y` khi được hỏi và bỏ qua lệnh trên.
3. Trên Telegram của **người thân**, mở đúng bot, bấm Start và gửi **đúng mã ngẫu nhiên** hiện ở laptop trong chat riêng. Quay lại laptop bấm Enter. Chỉ tiếp tục khi chương trình báo ghép xong. Bot phải dành riêng cho dự án, không có webhook hoặc chương trình khác cùng gọi getUpdates.
4. Chạy lại CHAY_MAY_CHU.bat và đợi MQTT hoạt động. Người thân gõ `/vitri`. Bot phải trả lời kèm nguồn, tuổi vị trí và liên kết Maps khi có tọa độ. Bật thông báo cho Telegram và cuộc trò chuyện. Việc hiện trên màn hình khóa tùy cài đặt điện thoại.
5. Báo trước cho người thân đây là lần **thử**. Giữ SOS đến khi thấy `SOS ARMED`, thả ra và đợi hết 5 giây. Bot gửi tin SOS. Chạm **Tôi đã nhận SOS**. Gậy phải in `ACK matched` và trở về `sos=none`. Chỉ tài khoản đã ghép trong chat đã cấu hình mới được bot chấp nhận.
6. Tin Telegram có trạng thái đã gửi chỉ cho biết [Bot API](https://core.telegram.org/bots/api#sendmessage) nhận yêu cầu. Người thân phải bấm xác nhận riêng. Nếu người thân chưa bấm, gậy giữ SOS chờ xử lý. Gửi lại cùng mã không tạo thêm dòng SOS trong cơ sở dữ liệu. Mạng lỗi giữa lúc Telegram nhận tin và lúc máy chủ ghi trạng thái vẫn có thể khiến bot gửi trùng.

## 6. Thử từng chức năng

| Thử nghiệm | Kết quả cần thấy |
|---|---|
| Đưa vật từ xa đến gần | CLEAR trên 1,5 m khi tiếp cận, FAR đến 1,5 m, NEAR đến 1 m, DANGER đến 0,5 m. Rung nhanh dần và liên tục ở DANGER. Khi đưa ra xa có độ trễ ngưỡng 10 cm. |
| Kiểm tra VL53L1X | `tof` in số khung và số lần khởi tạo. Thiếu mẫu hợp lệ quá 500 ms thì báo FAULT. Khi mất I²C hoặc ngừng trả khung, firmware thử khởi tạo lại sau 2 giây. Không rút dây khi đang cấp điện. |
| GPS ngoài trời | `gps` có bytes và NMEA_OK tăng. Khi đã có tọa độ mới, web hiện GPS trên gậy. Số vệ tinh dùng bằng 0 chưa đủ kết luận GPS hỏng. |
| GPS mất tín hiệu trong nhà | Sau khi mẫu GPS gậy cũ hơn 5 giây, web dùng mẫu điện thoại tối đa 30 giây, sai số Android báo tối đa 100 m. Có thể thử nơi điện thoại bắt được vị trí qua mạng. |
| Mất cả hai vị trí | Ghi rõ vị trí cũ tối đa 5 phút rồi ẩn tọa độ. SOS vẫn tạo được dù không có vị trí. |
| Tắt Bluetooth trong lúc thử | Web cảnh báo mất gậy, ngừng hiển thị số đo như mới. Nếu đã cho phép, điện thoại vẫn gửi vị trí của chính nó. Bật lại và đợi kết nối. |
| Nhấn ngắn dưới 2 giây | Không tạo SOS. |
| Giữ 2 giây, thả rồi nhấn lại trong 5 giây | Serial báo SOS CANCELLED. Không gửi Telegram. |
| Giữ 2 giây, thả và đợi hết thời gian hủy | WAIT_ACK. Kiểm tra sự kiện trên web, thử xác nhận bằng web rồi thử lượt tiếp theo qua Telegram. |
| Tắt dữ liệu di động và Wi-Fi, giữ BLE | Rung tại chỗ vẫn hoạt động. Sau khoảng 20 giây không có bản tin, web báo mất điện thoại. Thử SOS có báo trước, bật lại Internet và kiểm tra chỉ một sự kiện cùng mã. |
| Thử cảnh báo pin | Dùng tình huống Pin yếu trong dashboard mẫu hoặc chạy bộ test. Không cần xả cạn pin. Trên dữ liệu gậy thật, báo khi ước tính ≤15%, chỉ cho báo đợt mới sau khi đạt ≥20%. Mất số đo hiển thị dấu gạch. |
| Khóa màn hình Android | Sau 5–10 phút, thời điểm cập nhật web vẫn phải thay đổi. Nếu bị ngắt, kiểm tra quyền Bluetooth, thông báo, vị trí và chế độ tiết kiệm pin của hãng. |

**Khi đang chờ SOS** chỉ có một mã chờ trên gậy. Vẫn có thể gửi thông tin vị trí mới qua telemetry. Lệnh `ack` giả lập cũ đã bỏ. Xác nhận ứng dụng không có nghĩa là cứu hộ đã tới. Rung cảnh báo vật cản và lỗi cảm biến được ưu tiên hơn rung phản hồi SOS.

## 7. Đồng bộ Blynk của nhóm nếu cần

Mặc định phần này tắt. Chỉ điền `blynk.token` vào settings.json sau khi có Device Auth Token của đúng thiết bị. Đặt `blynk.host` theo máy chủ vùng của thiết bị, không mặc định suy ra từ địa chỉ web. Đổi các **giá trị tên** trong `blynk.streams` theo đúng tên Datastream hiện có hoặc để chuỗi trống cho trường chưa dùng. Không dùng số chân ảo để thay tên nếu tên khác.

| Tên mẫu | Kiểu gợi ý | Ý nghĩa |
|---|---|---|
| BatteryPct, BatteryV, BatteryValid | Integer 0–100, Double 0–5, Integer 0/1 | Pin ước tính, V, có số đo hay chưa |
| DistanceMm, Zone | Integer 0–4000, String | Khoảng cách và vùng |
| SOSPhase | String | IDLE, HOLD, CANCEL_WINDOW, WAIT_ACK |
| Position, Source | Location, String | Kinh độ trước vĩ độ theo [Blynk batch_ds](https://docs.blynk.io/en/blynk.cloud-mqtt-api/device-mqtt-api/datastreams), nguồn vị trí |
| GatewayOnline, CaneConnected | Integer 0/1 | Điện thoại và kết nối BLE |

Máy chủ đồng bộ sau khoảng 10 giây. Khi không có giá trị mới, Blynk có thể còn giữ số cũ. Dùng các cờ hợp lệ và Source để ẩn dữ liệu cũ. Đèn Online mặc định trên Blynk phản ánh kết nối của máy chủ cầu nối. Nếu nhóm dùng web HTML nhúng, cần đối chiếu thêm cách giao diện đó đọc dữ liệu. Chưa xác nhận tên thực trên tài khoản nhóm.

## 8. Dành cho người viết app và kiểm thử

- [Mã trên gậy](SmartCane/SmartCane.ino) giữ SDA GPIO8, SCL GPIO9, GPS TX → GPIO7, GPS RX tùy chọn ← GPIO6, SOS GPIO1 kéo xuống GND, S8550 GPIO2 kích mức thấp và ADC GPIO4. Không dùng MAX17043. Hệ số 3,84 / 1,15 lấy từ phép đo cũ. Kiểm tra lại nhiều mức so với đồng hồ trước khi tin % pin.
- [Giao thức BLE](SmartCane/Link.h) dùng ba UUID kết thúc phần đầu lần lượt d001, d002 và d003. Mỗi khung đọc mang nonce 12 byte, JSON mã hóa AES-GCM và tag 16 byte. Mã phản hồi 16 byte chỉ có trong bản tin BLE khi có SOS. Đây là bản thử, chưa đánh giá đầy đủ bảo mật thiết bị.
- [Gateway.java](Android/app/src/main/java/vn/smartcane/Gateway.java) đọc khung, chuyển đổi sang JSON schema 2. Xem mẫu đầu vào ở hàm packet trong [test_system.py](server/test_system.py). Không chạy bộ nhận schema 1 cũ. Điện thoại chỉ giữ cấu hình không bí mật và một SOS chưa được lưu trên máy chủ trong vùng riêng của app. Việc dừng chia sẻ không xóa lịch sử đã gửi.
- [core.py](server/core.py) chọn vị trí theo tuổi mẫu, xử lý pin và lưu cảnh báo. [server.py](server/server.py) xử lý MQTT, web, Telegram và Blynk. GET `/api/state` cần Authorization Bearer với web_password. POST `/api/ack` cùng xác thực, JSON chứa event_id. Mỗi lần nhấn xác nhận cần có người ra quyết định.
- SQLite lưu mẫu trong 24 giờ, web hiển thị tối đa 120 mẫu gần nhất. Dọn sự kiện pin và SOS đã xác nhận quá 30 ngày khi có mẫu mới. SOS chưa xác nhận được giữ lại. Bảo vệ cả file SQLite, CSV, settings.json và lịch sử Telegram. Chỉ chia sẻ vị trí sau khi người mang gậy đồng ý.
- Build Android từ thư mục Android bằng Android Studio, JDK 17, SDK 35 và Gradle 8.9. Có thể chạy `.\gradlew.bat assembleDebug`. APK kèm theo được biên dịch trực tiếp bằng Android Build Tools 35, ký thử riêng. Bản tự build có thể cần gỡ bản thử trước vì chữ ký khác. Ghi lại cấu hình trước khi gỡ.
- Muốn kiểm thử lại trên laptop mà không gửi tin thật, xem [KIEM_THU.md](KIEM_THU.md). Chỉ chuyển cho nhóm tệp ZIP sạch do mình đóng gói trước khi điền thông tin cá nhân.
