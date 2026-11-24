import threading
from socket import *
import json
import time

SERVER_ADDRESS = ("localhost", 8000)
clients = {}

lock = threading.Lock()
TIMEOUT = 10

server = socket(AF_INET, SOCK_DGRAM)
server.bind(SERVER_ADDRESS)

print(f"[SERVER] UDP Server running on port {SERVER_ADDRESS[1]}")


def broadcast_user_list():
    with lock:
        user_list = []

        for client_id, info in clients.items():
            user_list.append({
                "name": info["name"],
                "ip": info["ip"],
                "tcp_port": info["tcp_port"],
                "status": info["status"]
            })

        message = json.dumps({
            "type": "user_list",
            "users": user_list
        }).encode()

        addresses = [
            info["address"]
            for info in clients.values()
        ]

    for address in addresses:
        try:
            server.sendto(message, address)
        except OSError:
            pass


def remove_inactive_clients():
    while True:
        time.sleep(1)

        current_time = time.time()
        offline_users = []

        with lock:
            for client_id, info in list(clients.items()):

                if current_time - info["last_seen"] > TIMEOUT:
                    offline_users.append(info["name"])
                    del clients[client_id]

        for name in offline_users:
            print(f"[OFFLINE] {name} went offline")

        if offline_users:
            broadcast_user_list()


def receive_messages():
    while True:
        try:
            data, address = server.recvfrom(4096)
            message = json.loads(data.decode())

            if message.get("type") != "presence":
                continue

            client_id = message.get("client_id")
            name = message.get("name")
            tcp_port = message.get("tcp_port")
            status = message.get("status")

            if not all([
                isinstance(client_id, str),
                isinstance(name, str),
                isinstance(tcp_port, int),
                not isinstance(tcp_port, bool),
                1 <= tcp_port <= 65535,
                status in ("online", "away")
            ]):
                continue

            if not client_id or not name:
                continue

            current_time = time.time()

            with lock:
                is_new = client_id not in clients

                old_status = (
                    clients[client_id]["status"]
                    if not is_new else None
                )

                clients[client_id] = {
                    "name": name,
                    "ip": address[0],
                    "tcp_port": tcp_port,
                    "status": status,
                    "last_seen": current_time,
                    "address": address
                }

            if is_new:
                print(f"[ONLINE] {name} connected")

            elif old_status != status:
                print(f"[STATUS] {name}: {status}")

            broadcast_user_list()

        except (json.JSONDecodeError, UnicodeDecodeError):
            print("[WARNING] Invalid message received")

        except OSError:
            break


threading.Thread(target=receive_messages, daemon=True).start()

threading.Thread(target=remove_inactive_clients, daemon=True).start()

try:
    while True:
        time.sleep(1)

except KeyboardInterrupt:
    print("\n[SERVER] Server stopped")
    server.close()
