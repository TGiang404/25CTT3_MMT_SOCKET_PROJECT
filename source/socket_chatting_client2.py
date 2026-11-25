import socket
import threading
import json
import time
import uuid
import os
from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout
# CONFIG

SERVER_ADDRESS = ("localhost", 8000)
UDP_PORT = 6001
TCP_PORT = 5001

name = input("Enter your username: ")
client_id = str(uuid.uuid4())
status = "online"
running = True
client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.bind(("localhost", UDP_PORT))
client.settimeout(1)
peers = {}
unread = {}
message_history = {}
connections = {}
current_partner = None
lock = threading.RLock()
session = PromptSession(erase_when_done=True)

tcp_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
tcp_server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
tcp_server.bind(("localhost", TCP_PORT))
tcp_server.listen(20)


# SOURCE

def set_status(new_status):
    global status

    if new_status not in ("online", "away"):
        print("[ERROR] Status must be online or away.")
        return

    status = new_status

    # Tạo gói tin presence gửi đến UDP server
    message = {
        "type": "presence",
        "name": name,
        "ip": "localhost",
        "tcp_port": TCP_PORT,
        "status": status
    }

    try:
        data = json.dumps(message).encode("utf-8")

        client.sendto(
            data,
            SERVER_ADDRESS
        )

        print(f"[*] Your status is now: {status}")

    except OSError as e:
        print(f"[ERROR] Cannot update status: {e}")


def send_presence():
    while running:
        message = {
            "type": "presence",
            "client_id": client_id,
            "name": name,
            "tcp_port": TCP_PORT,
            "status": status
        }

        try:
            data = json.dumps(message).encode()

            client.sendto(data, SERVER_ADDRESS)

        except OSError:
            break

        time.sleep(3)


def receive_user_list():
    global peers

    while running:
        try:
            data, address = client.recvfrom(4096)
            message = json.loads(data.decode())

            if message.get("type") == "user_list":

                users = message.get("users", [])

                new_peers = {}

                for user in users:
                    peer_name = user.get("name")

                    if peer_name and peer_name != name:
                        new_peers[peer_name] = {
                            "ip": user.get("ip"),
                            "tcp_port": user.get("tcp_port"),
                            "status": user.get("status", "online")
                        }

                with lock:
                    changed = peers != new_peers

                    if changed:
                        peers = new_peers.copy()
                if changed:
                    print("\n[INFO] User list updated.")

        except socket.timeout:
            continue

        except (json.JSONDecodeError, UnicodeDecodeError):
            continue

        except OSError:
            break


def get_online_users():
    """Lấy danh sách peer đang online từ biến peers."""
    with lock:
        return [
            (name, info)
            for name, info in peers.items()
            if info.get("status", "online") == "online"
        ]


def show_users():
    users = get_online_users()

    print("\n========== ONLINE USERS ==========")

    if not users:
        print("No users online.")
    else:
        print(f"{'No.':<5}{'Name':<20}{'IP':<20}{'Status'}")
        print("-" * 60)

        for index, (name, info) in enumerate(users, start=1):
            ip = info.get("ip", "Unknown")
            status = info.get("status", "online")

            print(f"{index:<5}{name:<20}{ip:<20}{status}")

    print("==================================")

def resolve_peer(target):
    """Tìm peer theo tên hoặc số thứ tự trong danh sách online."""
    users = get_online_users()

    if target.isdigit():
        index = int(target) - 1

        if 0 <= index < len(users):
            return users[index][0]

        return None

    for name, info in users:
        if name.lower() == target.lower():
            return name

    return None

def send_json(sock, message):
    data = json.dumps(message).encode() + b"\n"
    sock.sendall(data)


def register_connection(peer_name, sock):
    with lock:
        old = connections.get(peer_name)

        if old is not None and old is not sock:
            try:
                old.close()
            except OSError:
                pass

        connections[peer_name] = sock


def handle_received_message(peer_name, message):
    if message.get("type") != "chat":
        return

    content = message.get("message", "")

    with lock:
        message_history.setdefault(peer_name, []).append({
            "sender": peer_name,
            "message": content,
            "time": time.strftime("%H:%M:%S")
        })

        is_current = (current_partner == peer_name)

        if not is_current:
            unread[peer_name] = unread.get(peer_name, 0) + 1
            unread_count = unread[peer_name]
        else:
            unread_count = 0

    # patch_stdout sẽ tự xử lý việc hiển thị phía trên dòng nhập
    if is_current:
        print(f"\n[{peer_name}]: {content}")
    else:
        print(
            f"\n[NOTIFICATION] New message from {peer_name} "
            f"(Unread: {unread_count})"
        )
        print(f"[{peer_name}]: {content}")


def chat_receiver(peer_name, sock):
    reader = sock.makefile("rb")

    try:
        while running:
            line = reader.readline()

            if not line:
                break

            message = json.loads(line.decode())

            handle_received_message(
                peer_name,
                message
            )

    except (OSError, ValueError):
        pass

    finally:
        reader.close()

        with lock:
            if connections.get(peer_name) is sock:
                del connections[peer_name]

        print(f"\n[DISCONNECTED] {peer_name}")


def connect_peer(peer_name):
    """Connect to another peer using TCP."""

    with lock:
        if peer_name in connections:
            return True

        peer = peers.get(peer_name)

    if not peer:
        print("[ERROR] Peer is not online")
        return False

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        sock.connect((peer["ip"], peer["tcp_port"]))

        send_json(sock, {
            "type": "hello",
            "name": name,
            "purpose": "chat"
        })

        register_connection(peer_name, sock)

        threading.Thread(
            target=chat_receiver,
            args=(peer_name, sock),
            daemon=True
        ).start()

        print(f"[CONNECTED] Chat with {peer_name}")

        return True

    except OSError as e:
        print(f"[ERROR] Connection failed: {e}")
        sock.close()
        return False


def accept_chat(peer_name, sock, reader):
    register_connection(peer_name, sock)

    print(f"\n[CONNECTED] {peer_name} connected to you")

    # Continue receiving messages
    try:
        while running:
            line = reader.readline()

            if not line:
                break

            message = json.loads(line.decode())

            handle_received_message(
                peer_name,
                message
            )
    except (OSError, ValueError):
        pass

    finally:
        reader.close()

        with lock:
            if connections.get(peer_name) is sock:
                del connections[peer_name]

        sock.close()
        print(f"\n[DISCONNECTED] {peer_name}")


def send_message(content):
    global current_partner

    if not current_partner:
        print("[ERROR] Select a chat partner first")
        return

    peer_name = current_partner

    with lock:
        sock = connections.get(peer_name)

    if not sock:
        print("[ERROR] Not connected to peer")
        return

    try:
        send_json(sock, {
            "type": "chat",
            "message": content
        })

        save_message(
            peer_name,
            content,
            "You"
        )

        print(f"[YOU]: {content}")

    except OSError:
        print("[ERROR] Cannot send message")


def switch_chat(peer_name):
    global current_partner

    # Kiểm tra peer có online không
    with lock:
        peer = peers.get(peer_name)
        connected = peer_name in connections

    if not peer:
        print("[ERROR] Peer is offline")
        return

    # Nếu chưa có kết nối thì kết nối TCP
    if not connected:
        if not connect_peer(peer_name):
            return

    # Chuyển người đang chat
    with lock:
        current_partner = peer_name

    # Hiển thị lịch sử
    show_chat_history(peer_name)

    print(f"[CHAT] Now chatting with {peer_name}")

#SEND FILE
def receive_exact(reader, size, output_file, peer_name):
    """Receive file data in chunks."""

    received = 0
    chunk_size = 4096

    while received < size:
        chunk = reader.read(min(chunk_size, size - received))

        if not chunk:
            raise ConnectionError("File transfer interrupted")

        output_file.write(chunk)
        received += len(chunk)

        percent = received * 100 / size if size else 100

        print(
            f"\r[RECEIVING {peer_name}] {percent:.1f}%",
            end="",
            flush=True
        )

    print(f"\n[RECEIVED] File from {peer_name}")


def receive_file(peer_name, reader):
    """Receive a file on a separate TCP connection."""

    header_line = reader.readline()

    if not header_line:
        return

    header = json.loads(header_line.decode())

    if header.get("type") != "file":
        return

    filename = os.path.basename(header.get("filename", ""))

    if not filename or filename in (".", ".."):
        return

    size = header.get("size")

    if not isinstance(size, int) or size < 0:
        return

    path = os.path.join("downloads", filename)

    # Avoid overwriting an existing file
    base, ext = os.path.splitext(filename)
    index = 1

    while os.path.exists(path):
        path = os.path.join(
            "downloads",
            f"{base}_{index}{ext}"
        )
        index += 1

    with open(path, "wb") as f:
        receive_exact(reader, size, f, peer_name)

    print(f"[SAVED] {path}")


def send_file(peer_name, filepath):
    """Send file in its own thread."""

    with lock:
        peer = peers.get(peer_name)

    if not peer:
        print("[ERROR] Peer is offline")
        return

    if not os.path.isfile(filepath):
        print("[ERROR] File not found")
        return

    try:
        size = os.path.getsize(filepath)
        filename = os.path.basename(filepath)

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        sock.connect((peer["ip"], peer["tcp_port"]))

        send_json(sock, {
            "type": "hello",
            "name": name,
            "purpose": "file"
        })

        send_json(sock, {
            "type": "file",
            "filename": filename,
            "size": size
        })

        sent = 0

        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(4096)

                if not chunk:
                    break

                sock.sendall(chunk)
                sent += len(chunk)

                percent = sent * 100 / size if size else 100

                print(
                    f"\r[SENDING {filename}] {percent:.1f}%",
                    end="",
                    flush=True
                )

        print(f"\n[SENT] {filename} to {peer_name}")
        sock.close()

    except OSError as e:
        print(f"\n[FILE ERROR] {e}")


def handle_tcp_connection(sock, address):
    reader = sock.makefile("rb")

    try:
        hello_line = reader.readline()

        if not hello_line:
            return

        hello = json.loads(hello_line.decode())

        if hello.get("type") != "hello":
            return

        peer_name = hello.get("name")
        purpose = hello.get("purpose")

        if not isinstance(peer_name, str) or not peer_name:
            return

        if purpose == "chat":
            accept_chat(peer_name, sock, reader)

        elif purpose == "file":
            receive_file(peer_name, reader)

    except (OSError, ValueError, ConnectionError) as e:
        print(f"\n[TCP ERROR] {e}")

    finally:
        try:
            reader.close()
        except OSError:
            pass

        sock.close()


def tcp_listener():
    while running:
        try:
            sock, address = tcp_server.accept()

            threading.Thread(
                target=handle_tcp_connection,
                args=(sock, address),
                daemon=True
            ).start()

        except OSError:
            break


def save_message(peer_name, message, sender):
    """Lưu tin nhắn theo từng peer"""

    with lock:
        if peer_name not in message_history:
            message_history[peer_name] = []

        message_history[peer_name].append({
            "sender": sender,
            "message": message,
            "time": time.strftime("%H:%M:%S")
        })

        # Nếu không phải người đang chat
        if sender != "You" and current_partner != peer_name:
            unread[peer_name] = unread.get(peer_name, 0) + 1

            print(
                f"\n[NOTIFICATION] {peer_name} sent you "
                f"a message! Unread: {unread[peer_name]}"
            )


def show_chat_history(peer_name):
    """Hiển thị lịch sử chat"""

    with lock:
        messages = list(message_history.get(peer_name, []))

        unread[peer_name] = 0

    print(f"\n========== CHAT WITH {peer_name} ==========")

    for msg in messages:
        print(
            f"[{msg['time']}] "
            f"{msg['sender']}: {msg['message']}"
        )

    print("==========================================")


def show_help():
    print("""
========== COMMANDS ==========

/list
    Show online users with number, name, IP and status

/chat <name|number>
    Open a chat with the selected user

<any text>
    Send a message to the current chat partner

/send <file>
    Send a file to the current chat partner

/leave
    Close the current chat

/status <online|away>
    Change your status

/help
    Show all commands

/quit
    Exit the program

==============================
""")


def command_loop():
    global running, current_partner

    show_help()

    with patch_stdout():
        while running:
            try:
                # Chỉ hiển thị dấu > tại vị trí nhập lệnh hoặc tin nhắn
                prompt = "> "

                text = session.prompt("> ").strip()

            except (KeyboardInterrupt, EOFError):
                text = "/quit"

            if not text:
                continue

            # Lệnh bắt đầu bằng /
            if text.startswith("/"):
                parts = text.split(maxsplit=1)
                command = parts[0].lower()
                argument = parts[1].strip() if len(parts) > 1 else ""

                # /list
                if command == "/list":
                    show_users()

                # /chat <name|number>
                elif command == "/chat":
                    if not argument:
                        print("Usage: /chat <name|number>")
                        continue

                    peer_name = resolve_peer(argument)

                    if peer_name is None:
                        print("[ERROR] User not found or offline.")
                        continue

                    switch_chat(peer_name)

                # /send <file>
                elif command == "/send":
                    if not argument:
                        print("Usage: /send <file>")
                        continue

                    if not current_partner:
                        print("[ERROR] You are not in a chat.")
                        continue

                    # Gửi file cho người đang chat
                    send_file(current_partner, argument)

                # /leave
                elif command == "/leave":
                    if not current_partner:
                        print("[ERROR] You are not in a chat.")
                        continue

                    old_partner = current_partner
                    current_partner = None

                    print(f"[*] You left the chat with {old_partner}.")

                    # Không đóng TCP connection.
                    # Vẫn giữ kết nối để nhận tin nhắn và thông báo unread.

                # /status <online|away>
                elif command == "/status":
                    if argument not in ("online", "away"):
                        print("Usage: /status <online|away>")
                        continue

                    set_status(argument)

                # /help
                elif command == "/help":
                    show_help()

                # /quit
                elif command == "/quit":
                    running = False
                    break

                else:
                    print("[ERROR] Unknown command. Type /help.")

            # Nội dung không bắt đầu bằng / là tin nhắn
            else:
                if not current_partner:
                    print("[ERROR] Open a chat first using /chat.")
                    continue

                # Hiển thị tin nhắn của client hiện tại

                send_message(text)


if __name__ == "__main__":
    threading.Thread(target=send_presence, daemon=True).start()
    threading.Thread(target=receive_user_list, daemon=True).start()

    threading.Thread(target=tcp_listener, daemon=True).start()
    command_loop()
    print(f"\n[CLIENT] {name} started")
    print(f"[CLIENT] TCP listening on port {TCP_PORT}")


