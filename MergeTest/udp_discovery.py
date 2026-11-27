import socket
import time
import threading


# ========== CONFIG ==========
UDP_PORT = 9999
BROADCAST_IP = "255.255.255.255"  # Limited broadcast
BROADCAST_INTERVAL = 3
PEER_TIMEOUT = 10
FORMAT = "utf-8"


# ========== PEER INFORMATION ==========
class PeerInfo:
    def __init__(self, name, ip, tcp_port, status):
        self.name = name
        self.ip = ip
        self.tcp_port = tcp_port
        self.status = status
        self.last_seen = time.monotonic()


# ========== SOCKET SETUP ==========
def get_local_ip():
    udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    try:
        # He dieu hanh chon IP nguon; khong gui ban tin UDP.
        udp_socket.connect(("8.8.8.8", 80))
        local_ip = udp_socket.getsockname()[0]

    finally:
        udp_socket.close()

    return local_ip


def setup_sender(local_ip):
    udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    udp_socket.bind((local_ip, 0))
    udp_socket.settimeout(1.0)
    return udp_socket


def setup_listener(listen_ip="0.0.0.0"):
    udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    udp_socket.bind((listen_ip, UDP_PORT))
    udp_socket.settimeout(1.0)
    return udp_socket


# ========== MESSAGE CREATION ==========
def make_presence_message(name, tcp_port, status):
    message = f"HELLO|{name}|{tcp_port}|{status}"
    return message.encode(FORMAT)


# ========== SEND BROADCAST ==========
def broadcast_presence(udp_socket, name, tcp_port, status, broadcast_ip=BROADCAST_IP):
    data = make_presence_message(name, tcp_port, status)

    try:
        udp_socket.sendto(data, (broadcast_ip, UDP_PORT))
    except OSError as e:
        print("[SEND ERROR]", e)
        return False

    return True


def broadcast_loop(udp_socket, local_info, status_lock, stop_event, broadcast_ip=BROADCAST_IP):
    while not stop_event.is_set():
        with status_lock:
            name = local_info["name"]
            tcp_port = local_info["tcp_port"]
            status = local_info["status"]

            broadcast_presence(
                udp_socket, name, tcp_port, status, broadcast_ip
            )

        stop_event.wait(BROADCAST_INTERVAL)


# ========== MESSAGE PARSING ==========
def parse_presence(data):
    try:
        message = data.decode(FORMAT)
    except UnicodeDecodeError:
        return None

    parts = message.split("|")

    if len(parts) != 4:
        return None

    message_type = parts[0]
    name = parts[1]
    port_text = parts[2]
    status = parts[3]

    if message_type != "HELLO":
        return None

    if not name.strip():
        return None

    if status not in ("online", "away"):
        return None

    try:
        tcp_port = int(port_text)
    except ValueError:
        return None

    if not (1 <= tcp_port <= 65535):
        return None

    return {
        "name": name,
        "tcp_port": tcp_port,
        "status": status
    }


# ========== PEER MANAGEMENT ==========
def update_peer(peers, peer_data, sender_ip):

    key = (sender_ip, peer_data["tcp_port"])

    if key not in peers:
        peer = PeerInfo(
            peer_data["name"],
            sender_ip,
            peer_data["tcp_port"],
            peer_data["status"]
        )

        peers[key] = peer
        return "new", peer

    peer = peers[key]

    changed = (
        peer.name != peer_data["name"]
        or peer.status != peer_data["status"]
    )

    peer.name = peer_data["name"]
    peer.status = peer_data["status"]
    peer.last_seen = time.monotonic()

    if changed:
        return "updated", peer

    return "heartbeat", peer


def peer_to_dict(peer):
    return {
        "name": peer.name,
        "ip": peer.ip,
        "tcp_port": peer.tcp_port,
        "status": peer.status,
        "last_seen": peer.last_seen
    }


# ========== TIMEOUT DETECTION ==========
def remove_timed_out_peers(peers, peers_lock):
    current_time = time.monotonic()
    expired = []

    with peers_lock:
        for key, peer in list(peers.items()):
            elapsed = current_time - peer.last_seen

            if elapsed > PEER_TIMEOUT and peer.status != "offline":
                peer.status = "offline"
                expired.append(peer_to_dict(peer))

    return expired


# ========== LISTENER THREAD ==========
def listen_loop(udp_socket, peers, peers_lock, stop_event, sender_address, on_event=None):
    while not stop_event.is_set():
        try:
            data, addr = udp_socket.recvfrom(65535)

        except socket.timeout:
            pass

        except OSError:
            stop_event.set()
            break

        else:
            if addr != sender_address and len(data) <= 1024:
                peer_data = parse_presence(data)

                if peer_data is not None:
                    sender_ip = addr[0]

                    with peers_lock:
                        event, peer = update_peer(
                            peers, peer_data, sender_ip
                        )
                        info = peer_to_dict(peer)

                    if on_event is not None:
                        if event == "new" or event == "updated":
                            on_event(event, info)

        expired = remove_timed_out_peers(peers, peers_lock)

        if on_event is not None:
            for info in expired:
                on_event("offline", info)


# ========== READ PEERS ==========
def get_peers(peers, peers_lock):
    peer_list = []

    with peers_lock:
        for peer in peers.values():
            info = peer_to_dict(peer)
            peer_list.append(info)

    return peer_list


# ========== CHANGE LOCAL STATUS ==========
def set_status(udp_socket, local_info, status_lock, status, broadcast_ip=BROADCAST_IP):
    if status not in ("online", "away"):
        return False

    with status_lock:
        if local_info["status"] == status:
            return True

        local_info["status"] = status
        name = local_info["name"]
        tcp_port = local_info["tcp_port"]

        # Gui ngay HELLO moi, khong cho het chu ky 3 giay.
        sent = broadcast_presence(
            udp_socket, name, tcp_port, status, broadcast_ip
        )

    return sent


# ========== SHUTDOWN ==========
def stop_udp(sender_socket, listener_socket, sender_thread, listener_thread, stop_event):
    stop_event.set()

    sender_thread.join()
    listener_thread.join()

    sender_socket.close()
    listener_socket.close()

# ========== EVENT DISPLAY ==========
def on_event(event, info):
    name = info["name"]
    ip = info["ip"]
    tcp_port = info["tcp_port"]
    status = info["status"]

    if event == "new":
        print(f"\n[NEW] {name} - {ip}:{tcp_port} - {status}")
    elif event == "updated":
        print(f"\n[UPDATED] {name} - {status}")
    elif event == "offline":
        print(f"\n[OFFLINE] {name}")


# ========== MAIN ==========
def main():
    # 1. Nhap thong tin
    name = input("Enter your name: ").strip()
    if not name or "|" in name:
        print("Invalid name!")
        return

    try:
        tcp_port = int(input("Enter TCP port: "))
    except ValueError:
        print("Invalid TCP port!")
        return

    if not (1 <= tcp_port <= 65535):
        print("Invalid TCP port!")
        return

    try:
        local_ip = get_local_ip()
    except OSError as e:
        print("Cannot determine local IPv4:", e)
        return

    if local_ip.startswith("127.") or local_ip == "0.0.0.0":
        print("Cannot determine a valid LAN IPv4!")
        return

    broadcast_ip = BROADCAST_IP

    print("Local IPv4:", local_ip)
    print("Broadcast IP:", broadcast_ip)

    local_info = {
        "name": name,
        "tcp_port": tcp_port,
        "status": "online"
    }

    # 2. Khoi tao bien quan ly
    peers = {}
    peers_lock = threading.Lock()
    status_lock = threading.Lock()
    stop_event = threading.Event()

    # 3. Khoi tao socket
    sender_socket = None
    try:
        sender_socket = setup_sender(local_ip)
        listener_socket = setup_listener()
    except OSError as e:
        print("Socket setup error:", e)
        if sender_socket is not None:
            sender_socket.close()
        return

    sender_address = sender_socket.getsockname()

    # 4. Khoi tao hai thread
    sender_thread = threading.Thread(
        target=broadcast_loop,
        args=(sender_socket, local_info, status_lock,
              stop_event, broadcast_ip)
    )

    listener_thread = threading.Thread(
        target=listen_loop,
        args=(listener_socket, peers, peers_lock,
              stop_event, sender_address, on_event)
    )

    # 5. Bat dau gui va nhan
    listener_thread.start()
    sender_thread.start()

    print("\n===== UDP LAN PEER DISCOVERY =====")
    print("Name:", name)
    print("TCP port:", tcp_port)
    print("Sender:", sender_address)
    print("Listener:", listener_socket.getsockname())
    print("Broadcast:", broadcast_ip, UDP_PORT)
    print("\nCommands: /list, /online, /away, /quit")

    # 6. Xu ly lenh
    try:
        while not stop_event.is_set():
            command = input("\n> ").strip()

            if command == "/list":
                peer_list = get_peers(peers, peers_lock)
                print("\n===== PEER LIST =====")

                if len(peer_list) == 0:
                    print("No peers found.")
                else:
                    for peer in peer_list:
                        print(peer["name"], peer["ip"],
                              peer["tcp_port"], peer["status"])

            elif command == "/online":
                sent = set_status(sender_socket, local_info,
                                  status_lock, "online", broadcast_ip)
                print("Your status: online")
                if not sent:
                    print("Could not send HELLO.")

            elif command == "/away":
                sent = set_status(sender_socket, local_info,
                                  status_lock, "away", broadcast_ip)
                print("Your status: away")
                if not sent:
                    print("Could not send HELLO.")

            elif command == "/quit":
                break

            else:
                print("Invalid command!")

    except (KeyboardInterrupt, EOFError):
        pass

    # 7. Dung UDP
    finally:
        stop_udp(sender_socket, listener_socket,
                 sender_thread, listener_thread, stop_event)
        print("UDP stopped.")


if __name__ == "__main__":
    main()

