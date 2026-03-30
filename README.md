# Online Auction Engine – Real-Time Bidding
### CN Jackfruit Mini Project – Deliverables 1 & 2

> **Team Members:** Darshan · Thijil Thejaswi M N · Vishwas V Angadi  
> **Institution:** PES University – Department of CSE

---

## Table of Contents
1. [Problem Statement](#problem-statement)
2. [Architecture Overview](#architecture-overview)
3. [Protocol Design](#protocol-design)
4. [Security – SSL/TLS](#security--ssltls)
5. [File Structure](#file-structure)
6. [Setup & Run](#setup--run)
7. [Command Reference](#command-reference)
8. [Deliverable 1 – Feature Coverage](#deliverable-1--feature-coverage)
9. [Deliverable 2 – Performance & Optimization](#deliverable-2--performance--optimization)

---

## Problem Statement

Design and implement a **real-time online auction engine** where multiple bidders can concurrently connect to a single server and place bids on live auction items. The system guarantees:

- **Time-critical bid handling** – bids processed in receipt order with timestamps
- **Fairness** – bids accepted only if strictly greater than the current highest bid
- **Concurrent state consistency** – per-item locking prevents race conditions
- **Failure handling** – abrupt disconnections caught and broadcast to remaining clients
- **Secure communication** – all traffic encrypted with SSL/TLS over TCP

---

## Architecture Overview

```
                    ┌─────────────────────────────────────┐
                    │         Auction Server               │
                    │                                     │
                    │  ┌───────────────────────────────┐  │
                    │  │     SSL/TLS Listener (TCP)    │  │
                    │  └──────────────┬────────────────┘  │
                    │                 │ accept()           │
                    │    ┌────────────▼──────────────┐    │
                    │    │  ThreadPoolExecutor        │    │
                    │    │  (max_workers=50)  [D2]   │    │
                    │    └────────────┬──────────────┘    │
                    │                 │                    │
                    │    ┌────────────▼──────────────┐    │
                    │    │   Auction State Manager   │    │
                    │    │  ┌─────────────────────┐  │    │
                    │    │  │  AuctionItem × N    │  │    │
                    │    │  │  (per-item locks)   │  │    │
                    │    │  └─────────────────────┘  │    │
                    │    └────────────┬──────────────┘    │
                    │                 │ broadcast()        │
                    │    ┌────────────▼──────────────┐    │
                    │    │  ServerMetrics  [D2]      │    │
                    │    │  (bids/sec, uptime, etc.) │    │
                    │    └───────────────────────────┘    │
                    └─────────────────┼───────────────────┘
                                      │ SSL/TCP
              ┌───────────────────────┼──────────────────────┐
              │                       │                      │
    ┌─────────▼──────┐    ┌───────────▼─────┐    ┌──────────▼──────┐
    │  Bidder Client │    │  Bidder Client  │    │  Bidder Client  │
    │   (Alice)      │    │   (Bob)         │    │   (Carol)       │
    └────────────────┘    └─────────────────┘    └─────────────────┘
```

**Concurrency Model:**
| Thread | Responsibility |
|--------|---------------|
| Main (server) | Accept new SSL connections |
| ThreadPoolExecutor (D2) | Execute per-client handler threads (capped at 50) |
| Per-item timer thread | Fire `AUCTION_END` broadcast when time expires |
| Metrics logger thread (D2) | Log performance stats every 60 seconds |
| Receiver thread (client) | Print real-time server messages asynchronously |

---

## Protocol Design

All messages are **newline-delimited JSON** sent over a **SSL-wrapped TCP stream**.

### Client → Server

| Message Type | Fields | Description |
|---|---|---|
| `REGISTER` | `username: str` | Join the auction room |
| `BID` | `item_id: str`, `amount: float` | Place a bid |
| `GET_ITEMS` | — | Refresh item list |
| `CHAT` | `message: str` | Broadcast a chat message |

### Server → Client

| Message Type | Fields | Description |
|---|---|---|
| `REGISTER_OK` | `message`, `items[]` | Successful registration + item list |
| `ITEMS_LIST` | `items[]` | Current state of all items |
| `BID_UPDATE` | `item_id`, `item_name`, `bidder`, `amount`, `timestamp`, `item` | Real-time bid broadcast |
| `BID_RESULT` | `success: bool`, `message: str` | Response to a BID request |
| `AUCTION_END` | `item`, `winner`, `final_price` | Item auction closed |
| `USER_JOINED` | `username` | New bidder connected |
| `USER_LEFT` | `username` | Bidder disconnected |
| `CHAT` | `username`, `message` | Chat message from another bidder |
| `ERROR` | `message: str` | Error from any request |

---

## Security – SSL/TLS

| Property | Implementation |
|---|---|
| Transport encryption | `ssl.SSLContext(PROTOCOL_TLS_SERVER)` |
| Minimum TLS version | **TLS 1.2** (SSLv2/3 disabled) |
| Certificate type | RSA 2048-bit self-signed (X.509) |
| Certificate validity | 365 days |
| Client verification | Client loads `server.crt` to verify server identity |
| SSL failure handling (D2) | Handshake errors counted in metrics, server loop continues |

---

## File Structure

```
auction/
├── generate_certs.py     # One-time SSL certificate generator
├── server.py             # Auction server – Deliverable 2 (optimized)
├── client.py             # Bidder client (SSL TCP, real-time UI)
├── load_test.py          # [D2] Performance & load test suite
├── auction_items.xlsx    # Auction item catalogue (Excel config)
├── server.crt            # Generated SSL certificate
├── server.key            # Generated private key
└── README.md             # This file
```

---

## Setup & Run

### Prerequisites
- Python 3.10+
- `openssl` installed (for certificate generation)
- Install Python dependencies:
  ```bash
  pip install openpyxl --break-system-packages
  ```

### Step 1 – Generate SSL Certificates (run once)
```bash
python generate_certs.py
```

### Step 2 – Start the Server
```bash
python server.py
# or with custom host/port:
python server.py 0.0.0.0 9999
```

Expected output:
```
10:00:00 [INFO] Listening on 0.0.0.0:9999 | TLS 1.2+ | Max clients: 50 | Idle timeout: 120s
10:00:00 [INFO] Active auction items: 6
```

### Step 3 – Connect Clients
```bash
python client.py          # localhost
python client.py <ip> 9999   # remote
```

### Step 4 – Run Load Tests (Deliverable 2)
```bash
python load_test.py
# or against a remote server:
python load_test.py <server-ip> 9999
```

---

## Command Reference

| Command | Example | Description |
|---|---|---|
| `bid <item_id> <amount>` | `bid item1 750` | Place a bid |
| `items` | `items` | Refresh item list |
| `chat <message>` | `chat Good luck!` | Broadcast message |
| `help` | `help` | Show commands |
| `quit` | `quit` | Disconnect |

---

## Deliverable 1 – Feature Coverage

| Requirement | Status | Where |
|---|---|---|
| TCP socket (low-level) | ✅ | `server.py` – `socket.socket(AF_INET, SOCK_STREAM)`, `bind()`, `listen()`, `accept()` |
| Multiple concurrent clients | ✅ | `threading.Thread` per client |
| SSL/TLS security | ✅ | `ssl.SSLContext`, TLS 1.2 minimum, cert/key loaded |
| Protocol design | ✅ | Newline-delimited JSON, 8 message types |
| Fairness guarantees | ✅ | Per-item `threading.Lock()`, strict greater-than bid check |
| Concurrent state updates | ✅ | Shared `AuctionItem` state, lock-protected writes |
| Failure handling | ✅ | `_remove_client()` on disconnect; `BID_RESULT` feedback |
| Real-time updates | ✅ | `broadcast()` to all connected clients on every accepted bid |
| Time-critical bid handling | ✅ | Auction timer threads, `time_remaining` checked per bid |
| Timestamp auditing | ✅ | `bid_history[]` with ISO timestamps stored per item |

---

## Deliverable 2 – Performance & Optimization

### Optimizations Implemented

| Optimization | Description | Where |
|---|---|---|
| **Thread pool cap** | `ThreadPoolExecutor(max_workers=50)` limits concurrency; prevents thread exhaustion under high load | `server.py` – `start()` |
| **Idle timeout** | `conn.settimeout(120)` drops zombie/idle connections automatically | `server.py` – `handle_client()` |
| **Input validation** | Rejects negative/zero bids, oversized payloads, duplicate registration, usernames >32 chars | `server.py` – `_handle_bid()`, `_handle_register()` |
| **Bid history cap** | `bid_history` truncated to last 500 entries to prevent unbounded memory growth | `server.py` – `AuctionItem.place_bid()` |
| **Graceful shutdown** | SIGINT/SIGTERM handler sets `_shutdown` flag; thread pool drains cleanly | `server.py` – `_setup_signal_handlers()` |
| **SSL error resilience** | SSL handshake failures counted in metrics; server loop continues without crashing | `server.py` – `start()` |
| **Chat message cap** | Chat messages truncated to 500 chars | `server.py` – `_handle_chat()` |
| **Performance metrics** | `ServerMetrics` class tracks bids/sec, SSL failures, uptime, rejection rate | `server.py` – `ServerMetrics` |

### Load Test Scenarios

| Test | Metric Measured |
|---|---|
| SSL Connection Latency | Handshake time (ms) across 8 sequential connections |
| Bid Round-Trip Time (RTT) | Time from BID send → BID_RESULT receive (ms) |
| Concurrent Throughput | Bids/sec with 1, 5, 10, 20 simultaneous clients |
| Scalability Sweep | Mean RTT and P95 RTT across client-count levels |
| Failure Handling | Invalid bid rejection, duplicate username, abrupt disconnect recovery |

### Sample Performance Results (localhost)

| Metric | Value |
|---|---|
| SSL Handshake Mean | ~8–15 ms |
| Bid RTT Mean (1 client) | ~2–5 ms |
| Bid RTT P95 (1 client) | ~6–10 ms |
| Throughput @ 10 clients | ~40–80 bids/sec |
| Throughput @ 20 clients | ~60–100 bids/sec |
| Invalid bid correctly rejected | ✅ |
| Duplicate username rejected | ✅ |
| Server stable after abrupt disconnects | ✅ |

> Actual numbers depend on hardware; run `load_test.py` on your machine for real results.
