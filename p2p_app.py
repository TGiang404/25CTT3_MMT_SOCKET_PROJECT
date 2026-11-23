import socket
import argparse
import time
import threading 
import colorama
import json
import os
import sys

try: 
    import readline
except ImportError:
    readline = None

PRINT_LOCK = threading.Lock()
PRINT_ICON = ">> "

PORT = 6767
PEERS = {}
PEERS_LOCK = threading.Lock()
CURRENT_CHAT = None
UNREAD_MESSAGE = {}

CHUNK_SIZE = 4096
SHARE_FILES = {}
SHARE_FILES_LOCK = threading.Lock()
AVAILABLE_FILES = {}

colorama.init(autoreset=True) 
RED = colorama.Fore.RED
GREEN = colorama.Fore.GREEN
CYAN = colorama.Fore.CYAN
YELLOW = colorama.Fore.YELLOW
LIGHT_YELLOW = colorama.Fore.LIGHTYELLOW_EX
LIGHT_RED = colorama.Fore.LIGHTRED_EX
RESET_COLOR = colorama.Fore.RESET

def make_socket(port=PORT):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if (hasattr(socket, "SO_REUSEPORT")):
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("", port))
    return s

def brcast_thread(my_name, brcast, tcp_port):
    s = make_socket(port=0)
    message = f"HELLO|{my_name}|{tcp_port}|online".encode()
    while True:
        try:
            s.sendto(message, (brcast, PORT))
        except Exception:
            pass
        time.sleep(3)

def listen_thread(my_name):
    s = make_socket(port=PORT)
    while True:
        try: 
            data, address = s.recvfrom(1024)
            message = data.decode("utf-8", errors="replace")
            parts = message.split("|")
            if len(parts) == 4 and parts[0] == "HELLO":
                if parts[1] == my_name:
                    continue
                peer_name = parts[1]
                tcp_port = int(parts[2])

                with PEERS_LOCK:
                    PEERS[peer_name] = {
                        "host_ip": address[0],
                        "tcp_port": tcp_port,
                        "last_seen": time.time(),
                    }
        except Exception:
            pass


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
    data = text.encode()
    header = len(data).to_bytes(4, byteorder="big")
    s.sendall(header + data)

def tcp_receiver_thread(my_name, connect, address):
    with connect:
        first_message = recv_message(connect)

        if not first_message:
            return

        if first_message.startswith("DOWNLOAD_REQUEST"):
            parts = first_message.split("|", 2)
            if len(parts) == 3:
                not_use, requester_name, filename = parts
                with SHARE_FILES_LOCK:
                    filepath = SHARE_FILES.get(filename)

                if not filepath or not os.path.isfile(filepath):
                    send_message(connect, "FILE_ERROR|File not found or sender exited app")
                    return

                try:
                    filesize = os.path.getsize(filepath)
                    send_message(connect, f"FILE_OK|{filesize}")

                    with open(filepath, "rb") as f:
                        while True:
                            chunk = f.read(CHUNK_SIZE)
                            if not chunk:
                                break
                            connect.sendall(chunk)

                    safe_print(f"{GREEN}[+] {requester_name} downloaded file {filename} successful!", True)
                except Exception as e:
                    safe_print(f"{LIGHT_RED}[-] Error when send file {filename}", True)
            return 

        if first_message.startswith("FILE|"):
            parts = first_message.split("|")
            if len(parts) == 4:
                sign, friend_name, filename, filesize_str = parts
                receive_file_handler(connect, friend_name, filename, int(filesize_str))
            return

        if not first_message.startswith("I_AM|"):
            return
        
        message_parts = first_message.split("|")
        friend_name = message_parts[1]

        while True:
            text = recv_message(connect)
            if not text:
                break

            if text.startswith("FILE_OFFER|"):
                offer_parts = text.split("|", 2)
                if len(offer_parts) == 3:
                    not_use, filename, filesize_str = offer_parts
                    filesize = int(filesize_str)
                    AVAILABLE_FILES.setdefault(friend_name, {})[filename] = filesize
                    history_text = f"[Sent file: {filename} ({filesize} bytes)]"
                    save_chat_history(my_name, friend_name, friend_name, history_text)

                    if CURRENT_CHAT == friend_name:
                        safe_print(
                            f"{YELLOW}[{friend_name} sent file] {CYAN}[{filename}]{RESET_COLOR} ({filesize} bytes)", True
                        )
                    else:
                        UNREAD_MESSAGE[friend_name] = UNREAD_MESSAGE.get(friend_name, 0) + 1
                continue

            save_chat_history(my_name, friend_name, sender=friend_name, text=text)

            if CURRENT_CHAT == friend_name:
                safe_print(f"{CYAN}[{friend_name}] {RESET_COLOR + text}", True)
            else:
                UNREAD_MESSAGE[friend_name] = UNREAD_MESSAGE.get(friend_name, 0) + 1

def tcp_acceptor_thread(my_name, my_tcp_port):
    my_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    my_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    my_socket.bind(("", my_tcp_port))
    my_socket.listen(3)

    while True:
        try:
            connect, address = my_socket.accept()
            t = threading.Thread(
                target=tcp_receiver_thread, 
                args=(my_name, connect, address), 
                daemon=True)
            t.start()
        except Exception:
            break

def save_chat_history(my_name, friend_name, sender, text):
    filename = f"{my_name}_chat_with_{friend_name}.json"
    history = []

    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as file:
                history = json.load(file)
        except json.JSONDecodeError:
            pass

    new_message = {
        "Sender": sender,
        "Message": text,
        "Time": time.strftime("%H:%M:%S")
    }
    history.append(new_message)

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(history, file, ensure_ascii=False, indent=4)
        
def print_chat_history(filename):
    if os.path.exists(filename):
        with open(filename, "r", encoding="utf-8") as file:
            history = json.load(file)
            for message in history[-10:]:
                print(f"{CYAN + message['Sender']}: {RESET_COLOR + message['Message']}")


def send_file_thread(my_name, friend_name, friend_ip, friend_port, filepath):
    filename = os.path.basename(filepath)
    filesize = os.path.getsize(filepath)

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((friend_ip, friend_port))
            send_message(s, f"FILE|{my_name}|{filename}|{filesize}")

            sent_bytes = 0
            last_percent = -10

            with open(filepath, "rb") as f:
                while sent_bytes < filesize:
                    chunk = f.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    s.sendall(chunk)
                    sent_bytes += len(chunk)

                    percent = int((sent_bytes / filesize) * 100)
                    if percent >= last_percent + 10 or percent == 100:
                        safe_print(
                            f"{YELLOW}[Sending {filename}]: {percent}%", True
                        )
                        last_percent = percent

                    if filesize == 0:
                        safe_print(
                            f"{YELLOW}[Send --> {friend_name}] {filename}: 100%", True
                        )

                    if sent_bytes == filesize:
                        safe_print(f"{GREEN}[Sent {filename} Successful --> {friend_name}]", True)
                        save_chat_history(my_name, friend_name, my_name, f"Sent {filename} ({filesize} bytes)")
    except Exception as e:
        safe_print(f"{LIGHT_RED}[-] File Sent Error: {filename} - {e}", True)

def receive_file_handler(connect, friend_name, filename, filesize):
    os.makedirs("downloads", exist_ok=True)
    safe_filename = os.path.basename(filename)
    save_path = os.path.join("downloads", safe_filename)

    receive_bytes = 0
    last_percent = -10
    success = False

    safe_print(f"[Get <-- {friend_name}] Loading {safe_filename}", True)

    try:
        with open(save_path, "wb") as f:
            while receive_bytes < filesize:
                to_read = min(CHUNK_SIZE, filesize - receive_bytes)
                chunk = connect.recv(to_read)
                if not chunk:
                    raise ConnectionError
                f.write(chunk)
                receive_bytes += len(chunk)
                percent = int((receive_bytes / filesize) * 100)
                if percent >= last_percent + 10 or percent == 100:
                    safe_print(
                        f"{CYAN} [Saving {filename}] {percent}%", True
                    )
                    last_percent = percent

                if receive_bytes == filesize:
                    success = True
                    safe_print(f"{GREEN}[+] Get Successful! [File save at {save_path}]", True)
                    save_chat_history()

    except Exception as e:
        safe_print(f"{RED}[-] Get File {safe_filename} Error: {e}", True)

    finally:
        if not success and os.path.exists(save_path):
            os.remove(save_path)
            safe_print(f"{RED}[!] Removed File: {save_path}", True)

def download_file_thread(my_name, friend_name, friend_ip, friend_port, filename):
    os.makedirs("downloads", exist_ok=True)
    safe_filename = os.path.basename(filename)
    save_path = os.path.join("downloads", safe_filename)
    success = False

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((friend_ip, friend_port))
            send_message(s, f"DOWNLOAD_REQUEST|{my_name}|{safe_filename}")

            response = recv_message(s)
            if not response:
                raise ConnectionError("No response from Sender")

            if response.startswith("FILE_ERROR"):
                error_message = response.split("|", 1)[1]
                safe_print(f"{LIGHT_RED}[-] Cannot download {safe_filename}: {error_message}", True)
                return

            if not response.startswith("FILE_OK"):
                raise ValueError("Response is not available")

            filesize = int(response.split("|", 1)[1])
            receive_bytes = 0
            last_percent = -10

            safe_print(f"{YELLOW}[Downloading {safe_filename}] Size: {filesize} (bytes)", True)

            with open(save_path, "wb") as f:
                while receive_bytes < filesize:
                    to_read = min(CHUNK_SIZE, filesize - receive_bytes)
                    chunk = s.recv(to_read)
                    if not chunk:
                        raise ConnectionError("Lost Connection while downloading file")

                    f.write(chunk)
                    receive_bytes += len(chunk)
                    percent = int((receive_bytes / filesize) * 100)
                    if percent >= last_percent + 10 or percent == 100:
                        safe_print(f"{CYAN}[Downloading {filename}] {percent}%", True)
                        last_percent = percent

                    if filesize == 0:
                        safe_print(f"{CYAN}[Downloading {filename}] 100%", True)

                    if receive_bytes == filesize:
                        success = True
                        safe_print(f"{GREEN}[+] Download Successful! [File: {filename}]", True)

    except Exception as e:
        safe_print(f"{LIGHT_RED}[-] Download file {filename} failed!", True)
    finally:
        if not success and os.path.exists(save_path):
            os.remove(save_path)
            safe_print(f"{LIGHT_RED}[!] Remove downloading file {filename}", True)


def safe_print(message, show_icon=True):
    sys.stdout.write("\r")
    sys.stdout.write("\033[K")
    sys.stdout.write(f"{message}\n")

    if show_icon:
        current_buffer = readline.get_line_buffer() if readline else ""
        sys.stdout.write(f"{PRINT_ICON}{current_buffer}")

    sys.stdout.flush



def main():
    p = argparse.ArgumentParser(description="Ayanokouji Family Chat")
    p.add_argument("--name", required=True, help="Your Name")
    p.add_argument("--tcp-port", type=int, default=5001, help="Your TCP Port")
    p.add_argument("--brcast", default="255.255.255.255", help="UDP Broadcast")
    a = p.parse_args()

    t_brcast = threading.Thread(
        target=brcast_thread,
        args=(a.name, a.brcast, a.tcp_port),
        daemon=True,
    )

    t_listen = threading.Thread(
        target=listen_thread,
        args=(a.name,),
        daemon=True
    )

    t_tcp_acceptor = threading.Thread(
        target=tcp_acceptor_thread,
        args=(a.name, a.tcp_port),
        daemon=True
    )

    t_brcast.start()
    t_listen.start()
    t_tcp_acceptor.start()

    safe_print(f"\n{GREEN +'[+]'} {CYAN + 'Active User:'} {RESET_COLOR + a.name}", False)
    safe_print(f"{GREEN +'[+]'} {CYAN + '/help'} {LIGHT_YELLOW + 'Existed Commands'} \n", False)

    while True:
        try:
            command = input(">> ").strip()
            if command == "/help":
                safe_print(f"{CYAN + '/list'} {LIGHT_YELLOW + 'Show User List'}", False)
                safe_print(f"{CYAN + '/status'} {LIGHT_YELLOW + 'Show Your Information'}", False)
                safe_print(f"{CYAN + '/chat Name'} {LIGHT_YELLOW + 'Chat With Name'}", False)
                safe_print(f"{CYAN + '/quit'} {LIGHT_YELLOW + 'Exit App'}", False)
            
            elif command == "/list":
                now = time.time()
                with PEERS_LOCK:
                    safe_print(YELLOW + "==== User List ====", False)
                    if not PEERS:
                        safe_print("No user online", False)
                    for name, info in PEERS.items():
                        is_online = (now - info["last_seen"]) <= 10
                        status = (GREEN + "Online") if is_online else (LIGHT_RED + "Offline")
                        unread = UNREAD_MESSAGE.get(name, 0)
                        if unread == 1:
                            unread_notice = (f"{LIGHT_YELLOW}({unread} Unread Message)") 
                        elif unread > 1:
                            unread_notice = (f"{LIGHT_YELLOW}({unread} Unread Messages)")
                        else:
                            unread_notice = ""
                        safe_print(f"{CYAN + name} {RESET_COLOR + 'is'} {status} {unread_notice}", False)
            
            elif command == "/status":
                safe_print(YELLOW + "==== Status ====", False)  
                safe_print(f"[*] {CYAN + 'Name:'} {RESET_COLOR + a.name}", False)
                safe_print(f"[*] {CYAN + 'IP Broadcast:'} {RESET_COLOR + a.brcast}", False)
                safe_print(f"[*] {CYAN + 'TCP Port:'} {RESET_COLOR + str(a.tcp_port)}", False)                
            
            elif command.startswith("/chat "):
                friend_name = command.split(" ", 1)[1].strip()
                with PEERS_LOCK:
                    if friend_name not in PEERS:
                        safe_print(f"{CYAN + friend_name} {RESET_COLOR + 'is'} {LIGHT_RED + 'Offline'}", False)
                        continue
                    friend_ip = PEERS[friend_name]["host_ip"]
                    friend_tcp_port = PEERS[friend_name]["tcp_port"]
                try:
                    chat_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    chat_socket.connect((friend_ip, friend_tcp_port))

                    send_message(chat_socket, f"I_AM|{a.name}")

                    global CURRENT_CHAT
                    CURRENT_CHAT = friend_name
                    if friend_name in UNREAD_MESSAGE:
                        UNREAD_MESSAGE[friend_name] = 0

                    safe_print(
                        f"{LIGHT_YELLOW} ==== Open Chat With {CYAN + friend_name} {LIGHT_YELLOW + '===='}", False
                    )
                    safe_print(f"{GREEN}[+] {CYAN}/leave {LIGHT_YELLOW}Exit Chat", False)
                    safe_print(f"{GREEN}[+] {CYAN}/send <filepath> {LIGHT_YELLOW}Send File", False)
                    safe_print(f"{GREEN}[+] {CYAN}/download <filename> {LIGHT_YELLOW}Download File", False)
               

                    history_file = f"{a.name}_chat_with_{friend_name}.json"
                    print_chat_history(history_file)

                    while True:
                        my_message = input(">> ").strip()
                        if my_message == "/leave":
                            break

                        if my_message.startswith("/send "):
                            filepath = my_message.split(" ", 1)[1].strip().strip('"')
                            if not os.path.isfile(filepath):
                                safe_print(f"{LIGHT_RED} Cannot find file: {filepath}")
                                continue

                            filename = os.path.basename(filepath)
                            filesize = os.path.getsize(filepath)

                            with SHARE_FILES_LOCK:
                                SHARE_FILES[filename] = filepath

                            send_message(chat_socket, f"FILE_OFFER|{filename}|{filesize}")
                            history_text = f"[Sent file: {filename} ({filesize} bytes)]"
                            save_chat_history(a.name, friend_name, a.name, history_text)
                            continue

                        if my_message.startswith("/download "):
                            request_filename = my_message.split(" ", 1)[1].strip().strip('"')
                            if not request_filename:
                                safe_print(f"{LIGHT_RED}[-] Enter File Name to download", True)
                                continue

                            friend_offers = AVAILABLE_FILES.get(friend_name, {})
                            if request_filename not in friend_offers:
                                safe_print(f"{YELLOW}[!] Requesting Download {request_filename}", False)

                            t_download = threading.Thread(
                                target = download_file_thread,
                                args = (a.name, friend_name, friend_ip, friend_tcp_port, request_filename),
                                daemon = True
                            )
                            t_download.start()
                            continue
                        
                        if my_message:
                            send_message(chat_socket, my_message)
                            save_chat_history(
                                my_name=a.name, friend_name=friend_name, 
                                sender=a.name, text=my_message
                            )
                except Exception as e:
                    safe_print(f"{LIGHT_RED}[-] Connect Error! {e}", False)
                finally:
                    CURRENT_CHAT = None
                    chat_socket.close()
                    safe_print(f"{LIGHT_YELLOW +'==== Close Chat With'} {CYAN + friend_name} {LIGHT_YELLOW + '===='}", False)                        

            elif command == "/quit":
                safe_print(GREEN + "==== EXIT APP SUCCESSFUL ====\n", False)
                break
        except KeyboardInterrupt:
            safe_print(colorama.Fore.MAGENTA + "\n Bye Bye!!", False)
            break

if __name__ == "__main__":
    main()
