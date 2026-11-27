import socket
import argparse
import time
import threading 
import colorama
import json
import os
# import sys
from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout

import udp_discovery

# ========== Config & Global Variable ==========
CHUNK_SIZE = 4096
PEERS = {}
PEERS_LOCK = threading.Lock()
STATUS_LOCK = threading.Lock()
STATE_LOCK = threading.RLock()
SHARE_FILES_LOCK = threading.Lock()
HISTORY_LOCK = threading.Lock()
STOP_EVENT = threading.Event()

CURRENT_CHAT = None
UNREAD_MESSAGE = {}
SHARE_FILES = {}
AVAILABLE_FILES = {}

SESSION = PromptSession(erase_when_done=True)

colorama.init(autoreset=True) 
RED = colorama.Fore.RED
GREEN = colorama.Fore.GREEN
CYAN = colorama.Fore.CYAN
YELLOW = colorama.Fore.YELLOW
LIGHT_YELLOW = colorama.Fore.LIGHTYELLOW_EX
LIGHT_RED = colorama.Fore.LIGHTRED_EX
RESET_COLOR = colorama.Fore.RESET

# ========== Callback & Peer List (UDP LAN) ==========

def on_peer_event(event, info):
    peer_name = info["name"]
    if event == "new":
        print(
            f"{GREEN}[+] {CYAN}{peer_name}{RESET_COLOR} joined "
            f"({info["ip"]}:{info["tcp_port"]}) [{info["status"]}]"
        )
    elif event == "updated":
        print(
            f"{YELLOW}[*] {CYAN}{peer_name}{RESET_COLOR} is now {info["status"]}"
        )
    elif event == "offline":
        print(
            f"{LIGHT_RED}[-] {CYAN}{peer_name}{RESET_COLOR} went offline"
        )

def get_sorted_peers():
    """Lấy danh sách peer từ udp_discovery và sắp xếp theo tên để cố định số thứ tự."""
    raw_peers = udp_discovery.get_peers(PEERS, PEERS_LOCK)
    return sorted(raw_peers, key=lambda p: p["name"].lower())

def resolve_peer(target):
    """Tìm thông tin peer theo số thứ tự trong /list hoặc theo tên."""
    peer_list = get_sorted_peers()
    if target.isdigit():
        index = int(target) - 1
        if 0 <= index < len(peer_list):
            return peer_list[index]
        return None

    for peer in peer_list:
        if peer["name"].lower() == target.lower():
            return peer
    return None

def show_user_list():
    """Hiển thị bảng danh sách user trong mạng LAN kèm số tin nhắn chưa đọc."""
    peer_list = get_sorted_peers()
    print(
        f"\n{YELLOW}============================== ONLINE USERS =============================="
    )
    if not peer_list:
        print("No users online.") 
    else:
        print(f"{'No.':<5}{'Name':<20}{'IP':<15}{'Port':<10}{'Status':<10}{'Unread'}")
        print("-" * 60)
        with STATE_LOCK:
            for idx, peer in enumerate(peer_list, start=1):
                p_name = peer["name"]
                p_status = peer["status"]
                if p_status == "online":
                    status_color = GREEN
                elif p_status == "away":
                    status_color = YELLOW
                else:
                    status_color = LIGHT_RED
                unread = UNREAD_MESSAGE.get(p_name, 0)
                unread_str = f"{LIGHT_YELLOW}{unread} new{RESET_COLOR}" if unread > 0 else "-"
                print(
                    f"{idx:<5}{CYAN}{p_name:<20}{RESET_COLOR}"
                    f"{peer['ip']:<15}{peer['tcp_port']:<10}"
                    f"{status_color}{p_status:<10}{RESET_COLOR}{unread_str}"
                )
    print(f"{YELLOW}==========================================================================")    

# ========== Dong Goi & Truyen tin nhan TCP (4-byte Header) ==========

def recv_all(s, length):
    data = b""
    while len(data) < length:
        packet = s.recv(length - len(data))
        if not packet:
            return None
        data += packet
    return data

def recv_message(s):
    header = recv_all(s, 4)
    if not header:
        return None
    message_length = int.from_bytes(header, byteorder="big")
    data = recv_all(s, message_length)
    if not data:
        return None
    data = data.decode("utf-8", errors="replace")
    return data

def send_message(s, text):
    data = text.encode("utf-8")
    header = len(data).to_bytes(4, byteorder="big")
    s.sendall(header + data)

# ========== Save & Show Message History (JSON) ==========

def save_chat_history(my_name, friend_name, sender, text):
    filename = f"{my_name}_chat_with_{friend_name}.json"
    with HISTORY_LOCK:
        history = []
        if os.path.exists(filename):
            try:
                with open(filename, "r", encoding="utf-8") as file:
                    history = json.load(file)
            except (json.JSONDecodeError, OSError):
                pass

        history.append({
            "Sender": sender,
            "Message": text,
            "Time": time.strftime("%H:%M:%S")
        })

        with open(filename, "w", encoding="utf-8") as file:
            json.dump(history, file, ensure_ascii=False, indent=4)

def print_chat_history(filename):
    with HISTORY_LOCK:
        if not os.path.exists(filename):
            return
        try:
            with open(filename, "r", encoding="utf-8") as file:
                history = json.load(file)
        except (json.JSONDecodeError, OSError):
            return
          
    for message in history[-10:]:
        print(
            f"[{message.get("Time", "")}] {CYAN}{message["Sender"]}: {RESET_COLOR}{message["Message"]}"
        )

# ========== Send File Multi Thread (OFFER -> DOWNLOAD_REQUEST) ==========
def get_unique_filepath(directory, filename):
    """Tạo đường dẫn lưu file không bị ghi đè (tự thêm _1, _2 nếu trùng tên)."""
    os.makedirs(directory, exist_ok=True)
    safe_filename = os.path.basename(filename)
    path = os.path.join(directory, safe_filename)
    base, ext = os.path.splitext(safe_filename)
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{index}{ext}")
        index += 1
    return path

def handle_file_upload(connect, requester_name, filename):
    """Luồng riêng phía Sender: đọc file từ ổ cứng và gửi cho bên yêu cầu tải."""
    with SHARE_FILES_LOCK:
        filepath = SHARE_FILES.get(filename)

    if not filepath or not os.path.isfile(filepath):
        send_message(connect, "FILE_ERROR|File not found or sender exited app")
        return

    try:
        filesize = os.path.getsize(filepath)
        send_message(connect, f"FILE_OK|{filesize}")

        with open(filepath, "rb") as f:
            while not STOP_EVENT.is_set():
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                connect.sendall(chunk)

        print(
            f"{GREEN}[+] {requester_name} downloaded '{filename}' ({filesize} bytes) successfully!"
        )
    except Exception as e:
        print(
            f"{LIGHT_RED}[-] Error sending file '{filename}': {e}"
        )

def download_file_thread(my_name, friend_name, friend_ip, friend_port, filename):
    """Luồng riêng phía Receiver: kết nối tới Sender để tải file đã được offer."""
    safe_filename = os.path.basename(filename)
    save_path = get_unique_filepath("downloads", safe_filename)
    success = False

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(10.0)
            s.connect((friend_ip, friend_port))
            send_message(s, f"DOWNLOAD_REQUEST|{my_name}|{safe_filename}")

            response = recv_message(s)
            if not response:
                raise ConnectionError("No response from sender")

            if response.startswith("FILE_ERROR"):
                error_message = response.split("|", 1)[1]
                print(
                    f"{LIGHT_RED}[-] Cannot download '{safe_filename}': {error_message}"
                )
                return

            if not response.startswith("FILE_OK"):
                raise ValueError("Invalid response header from sender")

            filesize = int(response.split("|", 1)[1])
            receive_bytes = 0
            last_percent = -10

            print(
                f"{YELLOW}[Downloading '{safe_filename}'] ({filesize} bytes)"
            )

            with open(save_path, "wb") as f:
                while receive_bytes < filesize:
                    to_read = min(CHUNK_SIZE, filesize - receive_bytes)
                    chunk = s.recv(to_read)
                    if not chunk:
                        raise ConnectionError("Lost connection while downloading")

                    f.write(chunk)
                    receive_bytes += len(chunk)

                    percent = int((receive_bytes / filesize) * 100) if filesize > 0 else 100
                    if percent >= last_percent + 10 or percent == 100:
                        print(
                            f"{CYAN}[Downloading '{safe_filename}'] {percent}%"
                        )
                        last_percent = percent

            if filesize == 0:
                print(
                    f"{CYAN}[Downloading '{safe_filename}'] 100%"
                )

            success = True
            print(
                f"{GREEN}[+] Download successful! Saved at: {save_path}"
            )
            save_chat_history(my_name, friend_name, my_name, f"[Downloaded file: {os.path.basename(save_path)}]")

    except Exception as e:
        print(
            f"{LIGHT_RED}[-] Download '{safe_filename}' failed: {e}"
        )
    finally:
        if not success and os.path.exists(save_path):
            os.remove(save_path)

# ========== Listen Thread & Connection TCP ==========

def tcp_receiver_thread(my_name, connect, address):
    with connect:
        first_message = recv_message(connect)

        if not first_message:
            return

        if first_message.startswith("DOWNLOAD_REQUEST|"):
            parts = first_message.split("|", 2)
            if len(parts) == 3:
                not_use, requester_name, filename = parts
                handle_file_upload(connect, requester_name, filename)
            return

        if not first_message.startswith("I_AM|"):
            return
        
        message_parts = first_message.split("|")
        friend_name = message_parts[1]

        while not STOP_EVENT.is_set():
            text = recv_message(connect)
            if not text:
                break

            if text.startswith("FILE_OFFER|"):
                offer_parts = text.split("|", 2)
                if len(offer_parts) == 3:
                    not_use, filename, filesize_str = offer_parts
                    filesize = int(filesize_str)
                    history_text = f"[Offered file: {filename} ({filesize} bytes)]"
                    save_chat_history(my_name, friend_name, friend_name, history_text)

                    with STATE_LOCK:
                        AVAILABLE_FILES.setdefault(friend_name, {})[filename] = filesize
                        is_current = (CURRENT_CHAT == friend_name)
                        if not is_current:
                            UNREAD_MESSAGE[friend_name] = UNREAD_MESSAGE.get(friend_name, 0) + 1
                            unread_cnt = UNREAD_MESSAGE[friend_name]

                    if is_current:
                        print(
                            f"{YELLOW}[File Offer from {friend_name}] {CYAN}{filename} "
                            f"{RESET_COLOR}({filesize} bytes) --> Type {GREEN}/download {filename}"
                        )
                    else:
                        print(
                            f"{YELLOW}[NOTIFICATION] {CYAN}{friend_name}{YELLOW} offered file '{filename}' "
                            f"(Unread: {unread_cnt})"
                        )
                continue

            save_chat_history(my_name, friend_name, sender=friend_name, text=text)

            with STATE_LOCK:
                is_current = (CURRENT_CHAT == friend_name)
                if not is_current:
                    UNREAD_MESSAGE[friend_name] = UNREAD_MESSAGE.get(friend_name, 0) + 1
                    unread_cnt = UNREAD_MESSAGE[friend_name]

            if is_current:
                print(
                    f"{CYAN}[{friend_name}]: {RESET_COLOR}{text}"
                )
            else:
                print(
                    f"{YELLOW}[NOTIFICATION] New message from {CYAN}{friend_name} "
                    f"{YELLOW}(Unread: {unread_cnt})"
               )

def tcp_acceptor_thread(my_name, my_tcp_port):
    my_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    my_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    my_socket.bind(("0.0.0.0", my_tcp_port))
    my_socket.listen(20)
    my_socket.settimeout(1.0)

    try:
        while not STOP_EVENT.is_set():
            try:
                connect, address = my_socket.accept()
                t = threading.Thread(
                    target=tcp_receiver_thread, 
                    args=(my_name, connect, address), 
                    daemon=True)
                t.start()
            except socket.timeout:
                continue
            except OSError:
                break
    finally:
        my_socket.close()

# ========== COMMAND FORMAT ==========
def show_help():
    print(f"\n{YELLOW}==================== COMMANDS ====================")
    print(f"{CYAN}/list{RESET_COLOR}                  Show online users in LAN")
    print(f"{CYAN}/chat <name|number>{RESET_COLOR}    Open chat with a peer")
    print(f"{CYAN}/status [online|away]{RESET_COLOR}  View info or update status")
    print(f"{CYAN}/help{RESET_COLOR}                  Show help menu")
    print(f"{CYAN}/quit{RESET_COLOR}                  Exit application")
    print(f"{YELLOW}==================================================")

def chat_room_loop(my_name, friend_name, friend_ip, friend_tcp_port):
    """Vòng lặp xử lý nhắn tin và gửi/tải file khi đang mở hội thoại với 1 peer."""
    global CURRENT_CHAT

    chat_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        chat_socket.connect((friend_ip, friend_tcp_port))
        send_message(chat_socket, f"I_AM|{my_name}")

        with STATE_LOCK:
            CURRENT_CHAT = friend_name
            UNREAD_MESSAGE[friend_name] = 0

        print(f"\n{LIGHT_YELLOW}=============== Open Chat With {CYAN}{friend_name}{LIGHT_YELLOW} ===============")
        print(f"{GREEN}[+] {CYAN}/send <filepath>{LIGHT_YELLOW}      Offer a file to {friend_name}")
        print(f"{GREEN}[+] {CYAN}/download <filename>{LIGHT_YELLOW}  Download offered file")
        print(f"{GREEN}[+] {CYAN}/leave{LIGHT_YELLOW}                Exit current chat\n")

        history_file = f"{my_name}_chat_with_{friend_name}.json"
        print_chat_history(history_file)

        while not STOP_EVENT.is_set():
            try:
                my_message = SESSION.prompt(">> ").strip()
            except (KeyboardInterrupt, EOFError):
                my_message = "/leave"

            if not my_message:
                continue

            if my_message == "/leave":
                break

            if my_message.startswith("/send "):
                filepath = my_message.split(" ", 1)[1].strip().strip('"')
                if not os.path.isfile(filepath):
                    print(f"{LIGHT_RED}[-] Cannot find file: {filepath}")
                    continue

                filename = os.path.basename(filepath)
                filesize = os.path.getsize(filepath)

                with SHARE_FILES_LOCK:
                    SHARE_FILES[filename] = filepath

                send_message(chat_socket, f"FILE_OFFER|{filename}|{filesize}")
                history_text = f"[Offered file: {filename} ({filesize} bytes)]"
                save_chat_history(my_name, friend_name, my_name, history_text)
                print(f"{GREEN}[+] Offered '{filename}' ({filesize} bytes) to {friend_name}")
                continue

            if my_message.startswith("/download "):
                request_filename = my_message.split(" ", 1)[1].strip().strip('"')
                if not request_filename:
                    print(f"{LIGHT_RED}[-] Usage: /download <filename>")
                    continue

                with STATE_LOCK:
                    friend_offers = AVAILABLE_FILES.get(friend_name, {})
                    is_offered = request_filename in friend_offers

                if not is_offered:
                    print(f"{YELLOW}[!] '{request_filename}' not in recent offers, requesting anyway...")

                t = threading.Thread(
                    target=download_file_thread,
                    args=(my_name, friend_name, friend_ip, friend_tcp_port, request_filename),
                    daemon=True
                )
                t.start()
                continue

            # Tin nhắn văn bản thông thường
            send_message(chat_socket, my_message)
            save_chat_history(my_name, friend_name, my_name, my_message)
            print(f"{GREEN}[You]: {RESET_COLOR}{my_message}")

    except Exception as e:
        print(f"{LIGHT_RED}[-] Connect Error with {friend_name}: {e}")
    finally:
        with STATE_LOCK:
            CURRENT_CHAT = None
        chat_socket.close()
        print(f"{LIGHT_YELLOW}=============== Close Chat With {CYAN}{friend_name}{LIGHT_YELLOW} ===============")

def main():
    parser = argparse.ArgumentParser(description="P2P LAN Chat & File Transfer")
    parser.add_argument("--name", help="Your Username")
    parser.add_argument("--tcp-port", type=int, default=5001, help="Your TCP Port (default: 5001)")
    parser.add_argument("--brcast", default=udp_discovery.BROADCAST_IP, help="Broadcast IP (default: 255.255.255.255)")
    args = parser.parse_args()

    my_name = args.name.strip() if args.name else input("Enter your username: ").strip()
    if not my_name or "|" in my_name:
        print(f"{RED}[ERROR] Invalid username (cannot be empty or contain '|')")
        return

    my_tcp_port = args.tcp_port
    if not (1 <= my_tcp_port <= 65535):
        print(f"{RED}[ERROR] Invalid TCP port")
        return

    # Tự động lấy IP LAN thật (hoặc 127.0.0.1 nếu chạy test nội bộ)
    if args.brcast.startswith("127."):
        local_ip = "127.0.0.1"
        listen_ip = "127.0.0.1"
    else:
        try:
            local_ip = udp_discovery.get_local_ip()
        except OSError:
            local_ip = "127.0.0.1"
        listen_ip = "0.0.0.0"

    local_info = {
        "name": my_name,
        "tcp_port": my_tcp_port,
        "status": "online"
    }

    # Khởi tạo socket UDP qua module udp_discovery
    try:
        sender_socket = udp_discovery.setup_sender(local_ip)
        listener_socket = udp_discovery.setup_listener(listen_ip)
    except OSError as e:
        print(f"{RED}[ERROR] Cannot bind UDP socket (port {udp_discovery.UDP_PORT} busy?): {e}")
        return

    sender_address = sender_socket.getsockname()

    # Khởi chạy 3 luồng nền: phát UDP, nghe UDP, lắng nghe TCP
    t_brcast = threading.Thread(
        target=udp_discovery.broadcast_loop,
        args=(sender_socket, local_info, STATUS_LOCK, STOP_EVENT, args.brcast),
        daemon=True
    )
    t_listen = threading.Thread(
        target=udp_discovery.listen_loop,
        args=(listener_socket, PEERS, PEERS_LOCK, STOP_EVENT, sender_address, on_peer_event),
        daemon=True
    )
    t_tcp_acceptor = threading.Thread(
        target=tcp_acceptor_thread,
        args=(my_name, my_tcp_port),
        daemon=True
    )

    t_listen.start()
    t_brcast.start()
    t_tcp_acceptor.start()

    with patch_stdout(raw=True):
        print(f"\n{GREEN}[+] {CYAN}Active User:{RESET_COLOR} {my_name} ({local_ip}:{my_tcp_port})")
        print(f"{GREEN}[+] {CYAN}Broadcast:{RESET_COLOR} {args.brcast}:{udp_discovery.UDP_PORT}")
        show_help()

        try:
            while not STOP_EVENT.is_set():
                try:
                    command = SESSION.prompt(">> ").strip()
                except (KeyboardInterrupt, EOFError):
                    command = "/quit"

                if not command:
                    continue

                if command == "/help":
                    show_help()

                elif command == "/list":
                    show_user_list()

                elif command == "/status" or command.startswith("/status "):
                    parts = command.split(maxsplit=1)
                    if len(parts) == 1:
                        with STATUS_LOCK:
                            cur_status = local_info["status"]
                        print(f"{YELLOW}===== Your Status =====")
                        print(f"[*] {CYAN}Name:{RESET_COLOR}      {my_name}")
                        print(f"[*] {CYAN}Local IP:{RESET_COLOR }  {local_ip}")
                        print(f"[*] {CYAN}TCP Port:{RESET_COLOR}  {my_tcp_port}")
                        print(f"[*] {CYAN}Status:{RESET_COLOR}    {cur_status}")
                    else:
                        new_status = parts[1].strip().lower()
                        if new_status in ("online", "away"):
                            udp_discovery.set_status(
                                sender_socket, local_info, STATUS_LOCK, new_status, args.brcast
                            )
                            print(f"{GREEN}[*] Status updated to: {new_status}")
                        else:
                            print(f"{LIGHT_RED}[-] Usage: /status <online|away>")

                elif command.startswith("/chat "):
                    target = command.split(" ", 1)[1].strip()
                    peer = resolve_peer(target)
                    if not peer:
                        print(f"{LIGHT_RED}[-] User '{target}' not found or offline.")
                        continue
                    if peer["status"] == "offline":
                        print(f"{LIGHT_RED}[-] User {peer["name"]} is offline")
                    chat_room_loop(my_name, peer["name"], peer["ip"], peer["tcp_port"])

                elif command == "/quit":
                    print(f"{GREEN}=============== EXIT APP SUCCESSFUL ===============")
                    break

                else:
                    print(f"{LIGHT_RED}[-] Unknown command. Type /help for available commands.")
        finally:
            STOP_EVENT.set()
            udp_discovery.stop_udp(sender_socket, listener_socket, t_brcast, t_listen, STOP_EVENT)

if __name__ == "__main__":
    main()
