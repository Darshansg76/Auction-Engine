"""
server.py  –  Online Auction Engine (Real-Time Bidding)
==========================================================
CN Jackfruit Mini Project – Deliverable 2

Deliverable 2 Improvements over D1:
  • ThreadPoolExecutor with MAX_CLIENTS cap (scalability)
  • Graceful shutdown via SIGINT/SIGTERM signal handlers
  • Per-client socket timeout to drop zombie/idle connections
  • Input validation: negative bids, oversized payloads, duplicate registration
  • Server-side performance metrics (bids/sec, SSL failures, uptime)
  • Bid history capped (MAX_BID_HISTORY) to prevent unbounded memory growth
  • Improved SSL handshake error handling – failures are counted, not fatal
"""

import socket, ssl, threading, json, time, sys, logging, os, signal
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

try:
    from openpyxl import load_workbook
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("AuctionServer")


class AuctionItem:
    MAX_BID_HISTORY = 500

    def __init__(self, item_id, name, starting_price, duration_secs):
        self.item_id = item_id
        self.name = name
        self.starting_price = starting_price
        self.current_price = starting_price
        self.highest_bidder = None
        self.bid_history = []
        self.start_time = time.time()
        self.duration = duration_secs
        self._lock = threading.Lock()

    @property
    def time_remaining(self):
        return max(0.0, self.duration - (time.time() - self.start_time))

    @property
    def is_active(self):
        return self.time_remaining > 0

    def place_bid(self, bidder, amount):
        """Thread-safe bid. D2: also rejects non-positive amounts."""
        if amount <= 0:
            return False, "Bid amount must be a positive number."
        with self._lock:
            if not self.is_active:
                return False, "Auction for this item has already ended."
            if amount <= self.current_price:
                return False, f"Bid must exceed current price of ${self.current_price:.2f}."
            ts = datetime.now().isoformat(timespec="milliseconds")
            self.current_price = amount
            self.highest_bidder = bidder
            self.bid_history.append({"bidder": bidder, "amount": amount, "timestamp": ts})
            if len(self.bid_history) > self.MAX_BID_HISTORY:
                self.bid_history = self.bid_history[-self.MAX_BID_HISTORY:]
            return True, f"Bid of ${amount:.2f} accepted!"

    def to_dict(self):
        return {
            "item_id": self.item_id, "name": self.name,
            "starting_price": self.starting_price,
            "current_price": round(self.current_price, 2),
            "highest_bidder": self.highest_bidder,
            "time_remaining": round(self.time_remaining, 1),
            "active": self.is_active, "total_bids": len(self.bid_history),
        }


class ServerMetrics:
    """Deliverable 2: lightweight thread-safe performance counters."""
    def __init__(self):
        self._lock = threading.Lock()
        self.total_conns = self.total_bids = self.rejected_bids = self.ssl_failures = 0
        self._start = time.time()

    def record_conn(self):
        with self._lock: self.total_conns += 1

    def record_bid(self, accepted):
        with self._lock:
            if accepted: self.total_bids += 1
            else: self.rejected_bids += 1

    def record_ssl_failure(self):
        with self._lock: self.ssl_failures += 1

    def log_report(self):
        uptime = time.time() - self._start
        with self._lock:
            log.info(
                "METRICS | uptime=%.0fs | conns=%d | bids=%d | rejected=%d | ssl_fail=%d | bids/min=%.1f",
                uptime, self.total_conns, self.total_bids, self.rejected_bids,
                self.ssl_failures, self.total_bids / (uptime / 60) if uptime > 0 else 0
            )


class AuctionServer:
    CERT_FILE = "server.crt"
    KEY_FILE  = "server.key"
    MAX_CLIENTS = 50           # D2: thread-pool cap
    CLIENT_TIMEOUT = 120       # D2: idle socket timeout (seconds)
    MAX_MSG_BYTES  = 4096      # D2: max recv buffer per call
    METRICS_INTERVAL = 60      # D2: seconds between metrics log
    EXCEL_CONFIG = "auction_items.xlsx"

    def __init__(self, host="0.0.0.0", port=9999):
        self.host = host
        self.port = port
        self.clients = {}
        self._clients_lock = threading.Lock()
        self.items = {}
        self.metrics = ServerMetrics()
        self._shutdown = False
        self._setup_auction_items()

    # ── Items ────────────────────────────────────────────────────────────────

    def _load_items_from_excel(self):
        if not OPENPYXL_AVAILABLE:
            log.warning("openpyxl not installed. Using default items.")
            return self._default_items()
        if not os.path.exists(self.EXCEL_CONFIG):
            log.warning("'%s' not found. Using default items.", self.EXCEL_CONFIG)
            return self._default_items()
        try:
            wb = load_workbook(self.EXCEL_CONFIG, data_only=True)
            ws = wb["Auction Items"]
            catalogue = []
            for row in ws.iter_rows(min_row=4, values_only=True):
                item_id, name, category, price, duration, desc, active = (
                    row[0], row[1], row[2], row[3], row[4], row[5], row[6])
                if not item_id or not name: continue
                if str(active).strip().upper() != "YES":
                    log.info("Skipping inactive item: %s", item_id); continue
                try: price = float(price); duration = int(duration)
                except: log.warning("Bad price/duration for '%s'. Skip.", item_id); continue
                catalogue.append(AuctionItem(str(item_id).strip(), str(name).strip(), price, duration))
                log.info("  Loaded: [%s] %s | $%.2f | %ds", item_id, name, price, duration)
            wb.close()
            return catalogue if catalogue else self._default_items()
        except Exception as e:
            log.error("Excel read error: %s. Using defaults.", e)
            return self._default_items()

    def _default_items(self):
        return [
            AuctionItem("item1", "Vintage Fender Guitar", 500.00, 180),
            AuctionItem("item2", "Antique Swiss Watch",  1000.00, 240),
            AuctionItem("item3", "Rare Oil Painting",    2000.00, 300),
            AuctionItem("item4", "First-Edition Book",    150.00, 120),
        ]

    def _setup_auction_items(self):
        log.info("Loading auction items from '%s'...", self.EXCEL_CONFIG)
        for item in self._load_items_from_excel():
            self.items[item.item_id] = item
            t = threading.Thread(target=self._auction_end_timer, args=(item,),
                                 name=f"Timer-{item.item_id}", daemon=True)
            t.start()
        log.info("Loaded %d active auction items.", len(self.items))

    def _auction_end_timer(self, item):
        time.sleep(item.duration)
        winner_msg = (f"Winner: {item.highest_bidder} at ${item.current_price:.2f}"
                      if item.highest_bidder else "No bids placed.")
        log.info("Auction ended – '%s'. %s", item.name, winner_msg)
        self.broadcast({"type": "AUCTION_END", "item": item.to_dict(),
                        "winner": item.highest_bidder, "final_price": round(item.current_price, 2)})

    # ── Networking ───────────────────────────────────────────────────────────

    def _build_ssl_context(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=self.CERT_FILE, keyfile=self.KEY_FILE)
        return ctx

    def broadcast(self, message, exclude=None):
        data = (json.dumps(message) + "\n").encode()
        with self._clients_lock:
            sockets = list(self.clients.keys())
        for conn in sockets:
            if conn is exclude: continue
            try: conn.sendall(data)
            except: pass

    def send_to(self, conn, message):
        try: conn.sendall((json.dumps(message) + "\n").encode())
        except Exception as e: log.warning("send_to failed: %s", e)

    # ── Client Handling ──────────────────────────────────────────────────────

    def handle_client(self, conn, addr):
        """Runs inside ThreadPoolExecutor. D2: idle timeout + payload guard."""
        log.info("New connection from %s", addr)
        self.metrics.record_conn()
        conn.settimeout(self.CLIENT_TIMEOUT)
        buf = ""
        try:
            while not self._shutdown:
                try: chunk = conn.recv(self.MAX_MSG_BYTES)
                except socket.timeout:
                    log.info("Client %s timed out (idle >%ds).", addr, self.CLIENT_TIMEOUT); break
                if not chunk: break
                buf += chunk.decode(errors="replace")
                if len(buf) > self.MAX_MSG_BYTES * 4:
                    log.warning("Oversized payload from %s. Dropping.", addr); break
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line: continue
                    try: msg = json.loads(line)
                    except json.JSONDecodeError:
                        self.send_to(conn, {"type": "ERROR", "message": "Invalid JSON."}); continue
                    response = self._process(conn, msg)
                    if response: self.send_to(conn, response)
        except (ConnectionResetError, ssl.SSLError, OSError) as e:
            log.warning("Connection error %s: %s", addr, e)
        finally:
            self._remove_client(conn)

    def _remove_client(self, conn):
        with self._clients_lock:
            username = self.clients.pop(conn, None)
        try: conn.close()
        except: pass
        if username:
            log.info("%s disconnected.", username)
            self.broadcast({"type": "USER_LEFT", "username": username})

    # ── Message Dispatcher ───────────────────────────────────────────────────

    def _process(self, conn, msg):
        t = msg.get("type", "").upper()
        if t == "REGISTER":   return self._handle_register(conn, msg)
        elif t == "GET_ITEMS": return self._handle_get_items()
        elif t == "BID":       return self._handle_bid(conn, msg)
        elif t == "CHAT":      self._handle_chat(conn, msg); return None
        else: return {"type": "ERROR", "message": f"Unknown message type: {t}"}

    # ── Handlers ─────────────────────────────────────────────────────────────

    def _handle_register(self, conn, msg):
        username = str(msg.get("username", "")).strip()
        if not username:
            return {"type": "ERROR", "message": "Username cannot be empty."}
        if len(username) > 32:
            return {"type": "ERROR", "message": "Username too long (max 32 chars)."}
        with self._clients_lock:
            if username in self.clients.values():
                return {"type": "ERROR", "message": "Username already taken. Choose another."}
            if conn in self.clients:
                return {"type": "ERROR", "message": "Already registered."}
            self.clients[conn] = username
        log.info("'%s' registered.", username)
        self.broadcast({"type": "USER_JOINED", "username": username}, exclude=conn)
        return {"type": "REGISTER_OK", "message": f"Welcome to the Auction, {username}!",
                "items": [item.to_dict() for item in self.items.values()]}

    def _handle_get_items(self):
        return {"type": "ITEMS_LIST", "items": [item.to_dict() for item in self.items.values()]}

    def _handle_bid(self, conn, msg):
        with self._clients_lock:
            username = self.clients.get(conn)
        if not username:
            return {"type": "ERROR", "message": "You must REGISTER before bidding."}
        item_id = str(msg.get("item_id", "")).strip()
        try: amount = float(msg.get("amount", 0))
        except (TypeError, ValueError):
            return {"type": "ERROR", "message": "Invalid bid amount – must be a number."}
        if not item_id:
            return {"type": "ERROR", "message": "item_id is required."}
        if amount <= 0:
            return {"type": "ERROR", "message": "Bid amount must be positive."}
        item = self.items.get(item_id)
        if not item:
            return {"type": "ERROR", "message": f"Item '{item_id}' not found."}
        success, message = item.place_bid(username, amount)
        self.metrics.record_bid(success)
        if success:
            log.info("BID accepted: %s $%.2f on '%s'", username, amount, item.name)
            self.broadcast({"type": "BID_UPDATE", "item_id": item_id, "item_name": item.name,
                            "bidder": username, "amount": round(amount, 2),
                            "timestamp": datetime.now().isoformat(timespec="milliseconds"),
                            "item": item.to_dict()})
        else:
            log.info("BID rejected for %s: %s", username, message)
        return {"type": "BID_RESULT", "success": success, "message": message}

    def _handle_chat(self, conn, msg):
        with self._clients_lock:
            username = self.clients.get(conn)
        if not username: return
        text = str(msg.get("message", "")).strip()
        if text:
            self.broadcast({"type": "CHAT", "username": username, "message": text[:500]}, exclude=conn)

    # ── Background Metrics Logger (D2) ───────────────────────────────────────

    def _metrics_logger(self):
        while not self._shutdown:
            time.sleep(self.METRICS_INTERVAL)
            with self._clients_lock: active = len(self.clients)
            log.info("Active clients: %d", active)
            self.metrics.log_report()

    # ── Graceful Shutdown (D2) ───────────────────────────────────────────────

    def _setup_signal_handlers(self):
        def _handler(sig, frame):
            log.info("Shutdown signal received. Stopping server...")
            self._shutdown = True
            try:
                s = socket.socket()
                s.connect(("127.0.0.1", self.port))
                s.close()
            except: pass
        signal.signal(signal.SIGINT,  _handler)
        signal.signal(signal.SIGTERM, _handler)

    # ── Start ────────────────────────────────────────────────────────────────

    def start(self):
        self._setup_signal_handlers()
        ssl_ctx = self._build_ssl_context()
        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        raw_sock.bind((self.host, self.port))
        raw_sock.listen(20)

        log.info("=" * 60)
        log.info("  Online Auction Engine – CN Jackfruit Project")
        log.info("  Deliverable 2 – Optimized Server")
        log.info("=" * 60)
        log.info("Listening on %s:%d | TLS 1.2+ | Max clients: %d | Idle timeout: %ds",
                 self.host, self.port, self.MAX_CLIENTS, self.CLIENT_TIMEOUT)
        log.info("Active auction items: %d", len(self.items))
        log.info("-" * 60)

        mt = threading.Thread(target=self._metrics_logger, name="MetricsLogger", daemon=True)
        mt.start()

        with ThreadPoolExecutor(max_workers=self.MAX_CLIENTS, thread_name_prefix="Client") as pool:
            with ssl_ctx.wrap_socket(raw_sock, server_side=True) as ssl_server:
                while not self._shutdown:
                    try:
                        conn, addr = ssl_server.accept()
                    except ssl.SSLError as e:
                        log.warning("SSL handshake failed: %s", e)
                        self.metrics.record_ssl_failure()
                        continue
                    except OSError:
                        break
                    if self._shutdown:
                        try: conn.close()
                        except: pass
                        break
                    pool.submit(self.handle_client, conn, addr)
                    with self._clients_lock: count = len(self.clients)
                    log.info("Client connected. Active: ~%d", count + 1)

        log.info("Server shut down cleanly. Final metrics:")
        self.metrics.log_report()


if __name__ == "__main__":
    HOST = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
    PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9999
    AuctionServer(HOST, PORT).start()
