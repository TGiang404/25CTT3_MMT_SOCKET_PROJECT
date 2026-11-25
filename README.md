# 25CTT3_MMT_SOCKET_PROJECT
# 25CTT3_MMT_SOCKET_PROJECT – TCP & UDP

## 📌 Introduction

This project is designed to help beginners understand and learn **Socket Programming in Python** using the built-in `socket` library.

The project provides practical examples of client-server communication using two common network transport protocols:

- **TCP (Transmission Control Protocol):** A connection-oriented protocol that provides reliable and ordered data transmission.
- **UDP (User Datagram Protocol):** A connectionless protocol that provides faster communication with lower overhead but does not guarantee data delivery or ordering.

Through this project, users can explore how network communication works and understand the differences between TCP and UDP through practical Python examples.

## 🎯 Project Objectives

- Understand the fundamentals of Socket Programming.
- Learn how client-server communication works.
- Practice creating TCP client-server applications.
- Practice creating UDP client-server applications.
- Understand the differences between TCP and UDP.
- Learn how to send and receive data between devices over a network.
- Develop basic network programming skills using Python.

## 🛠️ Technologies Used

- **Programming Language:** Python 3
- **Library:** `socket` (Python built-in library)
- **Protocols:** TCP and UDP
- **Development Tools:** Visual Studio Code / PyCharm / Terminal

## 📚 Network Protocols

### 1. TCP (Transmission Control Protocol)

TCP is a connection-oriented protocol that establishes a connection between the client and server before exchanging data.

**Characteristics:**
- Reliable data transmission.
- Guarantees data delivery through acknowledgments and retransmission.
- Maintains the correct order of data.
- Requires a connection between client and server.
- Uses a three-way handshake to establish a connection.

**Common Socket Functions:**

| Function | Description |
|---|---|
| `socket()` | Creates a socket |
| `bind()` | Binds a socket to an IP address and port |
| `listen()` | Waits for incoming connections |
| `accept()` | Accepts a client connection |
| `connect()` | Connects the client to the server |
| `send()` | Sends data |
| `recv()` | Receives data |
| `close()` | Closes the socket |

### 2. UDP (User Datagram Protocol)

UDP is a connectionless protocol that allows data to be sent without establishing a connection beforehand.

**Characteristics:**
- Faster communication with lower overhead.
- No connection establishment required.
- Does not guarantee data delivery.
- Does not guarantee packet ordering.
- Suitable for real-time applications.

**Common Socket Functions:**

| Function | Description |
|---|---|
| `socket()` | Creates a socket |
| `bind()` | Binds a socket to an IP address and port |
| `sendto()` | Sends data to a destination |
| `recvfrom()` | Receives data and sender information |
| `close()` | Closes the socket |

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/TGiang404/25CTT3_MMT_SOCKET_PROJECT.git
```

### 2. Navigate to the project directory

```bash
cd 25CTT3_MMT_SOCKET_PROJECT
```

### 3. Check Python version

```bash
python --version
```

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/TGiang404/25CTT3_MMT_SOCKET_PROJECT.git
```

### 2. Navigate to the project directory

```bash
cd 25CTT3_MMT_SOCKET_PROJECT
```

### 3. Check Python version

```bash
python --version
```

Python 3.10.x is recommended.

### 4. Install required library

Install `prompt_toolkit` using pip:

```bash
pip install prompt_toolkit
```

### 5. Check prompt_toolkit version

Verify that `prompt_toolkit` has been installed successfully:

```bash
pip show prompt_toolkit
```
Prompt_toolkit 3.x.x is recommended.
Alternatively, check the version directly using Python:

```bash
python -c "import prompt_toolkit; print(prompt_toolkit.__version__)"
```

### 6. Run the project

The project uses Python's built-in `socket` library and `prompt_toolkit` for interactive terminal input.
## 🚀 How to Run

### TCP Communication

**Step 1: Start the TCP Server**

Open a terminal and run:

```bash
python TCP/server.py
```

**Step 2: Start the TCP Client**

Open another terminal and run:

```bash
python TCP/client.py
```

**Step 3: Exchange messages**

The client and server can now communicate through a TCP connection.

### UDP Communication

**Step 1: Start the UDP Server**

```bash
python UDP/server.py
```

**Step 2: Start the UDP Client**

Open another terminal and run:

```bash
python UDP/client.py
```

**Step 3: Exchange messages**

The client sends datagrams to the server using UDP.

## 👥 Team Collaboration & Branching Strategy

This project is developed collaboratively by a team of 3 members. Each member works on a separate Git branch to avoid conflicts and keep the source code organized.

### 1. Branch Structure

The project uses 3 main development branches:

| Branch     | Responsibility                                    |
| ---------- | ------------------------------------------------- |
| `main`     | Main branch containing the stable project version |
| `member-1` | Development branch for Member 1                   |
| `member-2` | Development branch for Member 2                   |

> If all 3 members need separate development branches in addition to `main`, create `member-3` as well.

### 2. Clone the Repository

Each member clones the repository:

```bash
git clone https://github.com/TGiang404/25CTT3_MMT_SOCKET_PROJECT.git
cd 25CTT3_MMT_SOCKET_PROJECT
```

### 3. Switch to Your Own Branch

Each member switches to their assigned branch.

**MMinh**

```bash
git checkout Minh
```

**HHưng**

```bash
git checkout Hung
```

**GGiang**

```bash
git checkout Giang
```

If the branch does not exist locally:

```bash
git fetch origin
git checkout -b member-1 origin/member-1
```

Replace `member-1` with your assigned branch name.

### 4. Work on Your Branch

After making changes to the source code, commit and push your work:

```bash
git add .
git commit -m "Add TCP socket programming"
git push origin member-1
```

Each member should replace `member-1` with their own branch name.

### 5. Merge Changes into Main

When a member finishes their work:

1. Push all changes to their own branch.
2. Open the project repository on GitHub.
3. Create a Pull Request from their branch into `main`.
4. Review the code and resolve any conflicts if necessary.
5. Merge the Pull Request into `main`.

### 6. Update Your Local Main Branch

Before starting new work, update your local repository:

```bash
git checkout main
git pull origin main
```

Then update your own branch with the latest changes from `main`:

```bash
git checkout member-1
git merge main
```

Replace `member-1` with your own branch name.

### 7. Important Rules

- Each member should work on their assigned branch.
- Do not commit directly to `main`.
- Write clear and meaningful commit messages.
- Pull the latest changes before starting new tasks.
- Test your code before creating a Pull Request.
- Review changes before merging into `main`.

Following this workflow helps the team collaborate effectively, reduce merge conflicts, and maintain a stable main branch.


## 🔍 TCP vs UDP Comparison

| Criteria | TCP | UDP |
|---|---|---|
| Connection | Connection-oriented | Connectionless |
| Reliability | Reliable | No delivery guarantee |
| Data Ordering | Maintained | Not guaranteed |
| Speed | Generally higher overhead | Generally lower overhead |
| Data Transmission | Stream-based | Datagram-based |
| Handshake | Yes | No |
| Common Applications | HTTP(S), FTP, SSH | DNS, VoIP, Online Gaming |

## 💡 Learning Outcomes

After completing this project, users should be able to:

- Explain the basic concepts of Socket Programming.
- Understand the client-server architecture.
- Create TCP and UDP socket applications using Python.
- Send and receive messages between a client and server.
- Identify the differences between TCP and UDP.
- Understand how transport-layer protocols support network communication.

## 📖 References

- [Python Socket Programming Documentation](https://docs.python.org/3/library/socket.html)
- [Python Official Documentation](https://docs.python.org/3/)
- [RFC 9293 – Transmission Control Protocol (TCP)](https://www.rfc-editor.org/rfc/rfc9293)
- [RFC 768 – User Datagram Protocol (UDP)](https://www.rfc-editor.org/rfc/rfc768)


---

⭐ If this project helps you understand Python Socket Programming, feel free to give it a star!
