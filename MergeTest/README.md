# LAN CHAT & FILE SHARING USING TCP AND UDP SOCKETS

- Ứng dụng nhắn tin trực tiếp (Peer-to-Peer) và truyền tải tập tin trong mạng nội bộ (LAN)
- Ngôn ngữ sử dụng: Python
- Kết hợp **UDP Broadcast** và **TCP Multi-threading**
  - **UDP Broadcast**: Tự động khám phá thiết bị
  - **TCP Multi-threading**: Truyền tin nhắn, tập tin ổn định

---

## Tính năng chính

- **Tự động khám phá Peer trong LAN (UDP Discovery):**
  - Tự động nhận diện địa chỉ IPv4 nội bộ của máy và phát gói tin quảng bá định kỳ mỗi `3 giây` qua cổng UDP `9999`.
  - Tự động cập nhật trạng thái người dùng theo thời gian thực (`online`, `away`) và chuyển sang `offline` nếu không nhận được tín hiệu sau `10 giây`.
- **Nhắn tin P2P qua TCP (Framing Protocol):**
  - Đóng gói dữ liệu với **4-byte header** biểu thị độ dài gói tin, giúp loại bỏ hoàn toàn hiện tượng dính gói hoặc cắt gói trên luồng TCP.
  - Hỗ trợ thông báo tin nhắn mới và đếm số lượng tin nhắn chưa đọc (`Unread`) khi người dùng đang ở ngoài màn hình chính hoặc đang chat với người khác.
- **Truyền file đa luồng (Offer – Request Flow):**
  - Cơ chế gửi lời mời nhận file (`/send`) trước và chỉ truyền dữ liệu nhị phân chia nhỏ theo từng khối `4096 bytes` khi bên nhận chủ động tải (`/download`).
  - Luồng tải file chạy độc lập trên một kết nối TCP riêng biệt, cho phép hai bên vừa truyền file dung lượng lớn vừa nhắn tin bình thường mà không bị đứng giao diện.
  - Tự động đổi tên file nếu trùng (`file_1.ext`, `file_2.ext`) trong thư mục `downloads/` và tự động dọn dẹp file lỗi nếu rớt mạng giữa chừng.
- **Lưu trữ lịch sử hội thoại:**
  - Tự động lưu lịch sử tin nhắn và nhật ký gửi/nhận file ra file JSON cục bộ (`<Tên_của_bạn>_chat_with_<Tên_bạn_chat>.json`) và nạp lại 10 tin nhắn gần nhất mỗi khi mở phòng chat.
- **Giao diện dòng lệnh (CLI) bất đồng bộ:**
  - Sử dụng `prompt_toolkit` để giữ nguyên dòng đang nhập lệnh khi có thông báo mạng mới nhảy vào màn hình, kết hợp màu sắc phân biệt trạng thái từ `colorama`.

---

## Cấu trúc dự án

```text
.
├── main.py                  # Chương trình chính: giao diện CLI, luồng TCP chat & truyền file
├── udp_discovery.py         # Module khám phá peer qua UDP Broadcast và quản lý trạng thái
├── requirements.txt         # Danh sách các thư viện bên ngoài cần cài đặt
├── downloads/               # Thư mục tự động tạo để lưu các file tải về
└── *_chat_with_*.json       # Các file tự động tạo để lưu lịch sử trò chuyện cục bộ
```

---

## Cài đặt môi trường

Yêu cầu cài đặt **Python 3.8** trở lên để dùng được thư viện **prompt_toolkit**

1. Mở terminal tại thư mục chứa mã nguồn và cài đặt các thư viện phụ thuộc:
   ```bash
   python -m pip install -r requirements.txt
   ```
   _(Hoặc cài trực tiếp: `python -m pip install colorama prompt_toolkit`)_

---

## Hướng dẫn sử dụng

### 1. Khởi chạy ứng dụng

Chương trình yêu cầu truyền tên người dùng (`--name`) và cổng lắng nghe TCP (`--tcp-port`):

- **Chạy giữa nhiều máy tính trong cùng mạng LAN / Wi-Fi:**
  - Trên Máy 1:
    ```bash
    python main.py --name Alice --tcp-port 5001
    ```
  - Trên Máy 2:
    ```bash
    python main.py --name Bob --tcp-port 5002
    ```

- **Chạy kiểm thử nhiều cửa sổ trên cùng một máy tính (Localhost):**
  ```bash
  python main.py --name Alice --tcp-port 5001 --brcast 127.255.255.255
  python main.py --name Bob --tcp-port 5002 --brcast 127.255.255.255
  ```

### 2. Các lệnh điều khiển chính

| Lệnh                     | Mô tả                                                                               |
| :----------------------- | :---------------------------------------------------------------------------------- |
| `/list`                  | Hiển thị danh sách người dùng trong LAN kèm IP, Port, trạng thái và số tin chưa đọc |
| `/chat <name\|number>`   | Mở phòng chat với một người dùng theo tên hoặc số thứ tự trong `/list`              |
| `/status`                | Xem thông tin cá nhân (Tên, IP LAN, TCP Port, Trạng thái hiện tại)                  |
| `/status <online\|away>` | Cập nhật trạng thái hoạt động và phát thông báo ngay lập tức cho mọi người          |
| `/help`                  | Hiển thị bảng hướng dẫn các câu lệnh                                                |
| `/quit`                  | Đóng toàn bộ socket, dừng các luồng nền và thoát ứng dụng                           |

### 3. Các lệnh bên trong phòng chat (`/chat`)

| Lệnh                   | Mô tả                                                                             |
| :--------------------- | :-------------------------------------------------------------------------------- |
| `<nội dung tin nhắn>`  | Gửi tin nhắn văn bản trực tiếp tới người đang trò chuyện                          |
| `/send <filepath>`     | Đăng ký chia sẻ tập tin và gửi thông báo mời tải tới đối phương                   |
| `/download <filename>` | Kết nối tới máy đối phương và tải tập tin đã được chia sẻ về thư mục `downloads/` |
| `/leave`               | Rời phòng chat hiện tại để quay về màn hình lệnh chính                            |

---

## Kiến trúc giao thức

### 1. Giao thức khám phá Peer (UDP Port `9999`)

- **Gói tin quảng bá (Broadcast mỗi 3s):**
  ```text
  HELLO|<username>|<tcp_port>|<online|away>
  ```
- **Cơ chế Timeout:** Nếu quá `10s` không nhận được gói `HELLO` từ một peer, hệ thống tự động đánh dấu peer đó sang trạng thái `offline`.

### 2. Giao thức truyền tin & tập tin (TCP)

Mọi gói tin điều khiển và tin nhắn văn bản đều được đóng gói theo cấu trúc: `[4 bytes độ dài Payload] + [Payload UTF-8]`.

- **Luồng nhắn tin & mời gửi file:**
  - Mở kết nối: `I_AM|<sender_name>`
  - Tin nhắn văn bản: `<nội dung tin nhắn>`
  - Mời tải file: `FILE_OFFER|<filename>|<filesize_in_bytes>`
- **Luồng tải file (Kết nối TCP độc lập):**
  - Bên nhận gửi yêu cầu: `DOWNLOAD_REQUEST|<requester_name>|<filename>`
  - Bên gửi phản hồi hợp lệ: `FILE_OK|<filesize_in_bytes>` $\rightarrow$ sau đó truyền liên tiếp các khối dữ liệu thô (`4096 bytes/chunk`) cho đến khi đủ dung lượng.
  - Bên gửi phản hồi lỗi (file không tồn tại): `FILE_ERROR|<error_message>`

---

## Lưu ý khi kiểm thử mạng LAN

- **Tường lửa Windows:** Nếu hai máy đã thấy nhau qua `/list` nhưng bị lỗi `[WinError 10060]` khi dùng `/chat` hoặc `/download`, hãy cấp quyền truy cập mạng **Private & Public** cho `python.exe` hoặc mở cổng TCP trên máy nhận bằng Command Prompt (quyền Administrator):
  ```cmd
  netsh advfirewall firewall add rule name=PythonP2P5001 dir=in action=allow protocol=TCP localport=5001
  ```
- **Hạ tầng mạng:** Nên sử dụng mạng Wi-Fi nội bộ hoặc điểm phát sóng di động (Mobile Hotspot). Tránh dùng Wi-Fi công cộng/trường học có bật tính năng _Client Isolation_ (chặn giao tiếp ngang hàng giữa các thiết bị).
