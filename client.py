"""
client.py  –  Online Auction Engine (Real-Time Bidding) – Bidder Client
=========================================================================
CN Jackfruit Mini Project – Deliverable 1

Features:
  • Connects to the SSL/TLS auction server over TCP
  • Separate thread for receiving real-time broadcast messages
  • Supports bidding, item listing, and in-auction chat
  • Certificate verification against server.crt (self-signed support)

Usage:
    python client.py [host] [port]
    Defaults: host=localhost  port=9999

Commands (after login):
    bid <item_id> <amount>   – place a bid
    items                    – refresh item list
    chat <text>              – send a chat message to all bidders
    help                     – show this help
    quit                     – disconnect
"""

import socket
import ssl
import json
import threading
import sys
import os
import time


# ─── ANSI Colour Helpers ─────────────────────────────────────────────────────
RESET  = "\033[0m"
BOLD   = "\033[1m"
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BLUE   = "\033[94m"
GRAY   = "\033[90m"


def cprint(color: str, text: str):
    print(f"{color}{text}{RESET}")


def prompt():
    print(f"{BOLD}> {RESET}", end="", flush=True)


# ─── Auction Client ──────────────────────────────────────────────────────────
class AuctionClient:
    """
    Bidder client for the SSL auction server.

    Threading model:
      • Main thread    : reads user input and sends commands.
      • Receiver thread: listens for and prints server messages asynchronously.
    """

    CERT_FILE = "server.crt"

    def __init__(self, host: str = "localhost", port: int = 9999):
        self.host     = host
        self.port     = port
        self.conn: ssl.SSLSocket | None = None
        self.username: str = ""
        self.running  = False
        self._buf     = ""
        self._send_lock = threading.Lock()

    # ── Connection ───────────────────────────────────────────────────────────

    def connect(self):
        """Establish an SSL/TLS TCP connection to the auction server."""
        ctx = ssl.create_default_context()

        # Load the server's self-signed certificate for verification
        if os.path.exists(self.CERT_FILE):
            ctx.load_verify_locations(self.CERT_FILE)
        else:
            # If cert file not found, disable hostname check (dev fallback)
            print(f"{YELLOW}[WARN] {self.CERT_FILE} not found – skipping cert verification.{RESET}")
            ctx.check_hostname = False
            ctx.verify_mode    = ssl.CERT_NONE

        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.settimeout(10)
        self.conn = ctx.wrap_socket(raw_sock, server_hostname=self.host)
        self.conn.connect((self.host, self.port))
        self.conn.settimeout(None)   # blocking after handshake
        self.running = True

        cipher = self.conn.cipher()
        cprint(GREEN, f"[SSL] Connected to {self.host}:{self.port}")
        cprint(GRAY,  f"      Cipher: {cipher[0]}  |  TLS: {cipher[1]}")

    # ── Send / Receive ───────────────────────────────────────────────────────

    def _send(self, message: dict):
        """Thread-safe JSON send over SSL socket."""
        data = (json.dumps(message) + "\n").encode()
        with self._send_lock:
            try:
                self.conn.sendall(data)
            except Exception as e:
                cprint(RED, f"[ERROR] Send failed: {e}")
                self.running = False

    def _receive_loop(self):
        """
        Dedicated thread: continuously reads newline-terminated JSON messages
        from the server and dispatches them to the display handler.
        """
        while self.running:
            try:
                chunk = self.conn.recv(4096)
                if not chunk:
                    cprint(RED, "\n[INFO] Server closed the connection.")
                    self.running = False
                    break
                self._buf += chunk.decode(errors="replace")

                while "\n" in self._buf:
                    line, self._buf = self._buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                        self._display(msg)
                    except json.JSONDecodeError:
                        cprint(RED, f"[WARN] Bad JSON from server: {line[:80]}")

            except (ConnectionResetError, ssl.SSLError, OSError):
                if self.running:
                    cprint(RED, "\n[ERROR] Lost connection to server.")
                self.running = False
                break

    # ── Message Display ──────────────────────────────────────────────────────

    def _display(self, msg: dict):
        """Render a server message to the terminal."""
        t = msg.get("type", "")

        # After printing, re-draw the prompt for the user
        def reprint_prompt():
            prompt()

        if t == "REGISTER_OK":
            cprint(GREEN, f"\n✅  {msg['message']}")
            cprint(CYAN,  "\n════════════════ ACTIVE AUCTION ITEMS ════════════════")
            for item in msg.get("items", []):
                self._print_item(item)
            cprint(CYAN,  "══════════════════════════════════════════════════════")
            self._print_help()

        elif t == "ITEMS_LIST":
            cprint(CYAN, "\n════════════════ AUCTION ITEMS ════════════════")
            for item in msg.get("items", []):
                self._print_item(item)
            cprint(CYAN, "═══════════════════════════════════════════════")

        elif t == "BID_UPDATE":
            cprint(YELLOW, (
                f"\n🔔 BID UPDATE │ {msg['item_name']}"
                f" │ ${msg['amount']:.2f} by {BOLD}{msg['bidder']}{RESET}{YELLOW}"
                f" │ {msg['timestamp']}"
            ))
            item = msg.get("item", {})
            cprint(GRAY, (
                f"   Current: ${item.get('current_price', 0):.2f}"
                f"  │  Time left: {item.get('time_remaining', 0):.1f}s"
                f"  │  Total bids: {item.get('total_bids', 0)}"
            ))

        elif t == "BID_RESULT":
            if msg["success"]:
                cprint(GREEN, f"✅  {msg['message']}")
            else:
                cprint(RED,   f"❌  {msg['message']}")

        elif t == "AUCTION_END":
            item = msg.get("item", {})
            cprint(BLUE, f"\n🏁  AUCTION ENDED: {BOLD}{item.get('name','')}{RESET}{BLUE}")
            if msg.get("winner"):
                cprint(BLUE, f"    Winner : {BOLD}{msg['winner']}{RESET}{BLUE}")
                cprint(BLUE, f"    Price  : ${msg['final_price']:.2f}")
            else:
                cprint(BLUE,  "    No bids were placed.")

        elif t == "USER_JOINED":
            cprint(GRAY, f"\n👤  {msg['username']} joined the auction room.")

        elif t == "USER_LEFT":
            cprint(GRAY, f"\n👤  {msg['username']} left the auction room.")

        elif t == "CHAT":
            cprint(CYAN, f"\n💬  {BOLD}{msg['username']}{RESET}{CYAN}: {msg['message']}")

        elif t == "ERROR":
            cprint(RED, f"\n❌  {msg['message']}")

        else:
            cprint(GRAY, f"\n[?] Unknown message: {msg}")

        reprint_prompt()

    def _print_item(self, item: dict):
        status = f"{GREEN}● ACTIVE{RESET}" if item.get("active") else f"{RED}■ ENDED{RESET}"
        bidder = item.get("highest_bidder") or "None"
        print(
            f"  {BOLD}[{item['item_id']}]{RESET}"
            f"  {item['name']:<28}"
            f"  Price: {YELLOW}${item['current_price']:<8.2f}{RESET}"
            f"  Leader: {BOLD}{bidder:<15}{RESET}"
            f"  ⏱ {item['time_remaining']:>6.1f}s  {status}"
        )

    def _print_help(self):
        cprint(GRAY, "\nCommands:")
        cprint(GRAY, "  bid <item_id> <amount>   – place a bid  (e.g. bid item1 550)")
        cprint(GRAY, "  items                    – refresh item list")
        cprint(GRAY, "  chat <text>              – broadcast a message")
        cprint(GRAY, "  help                     – show this help")
        cprint(GRAY, "  quit                     – disconnect\n")

    # ── Command Loop ─────────────────────────────────────────────────────────

    def _command_loop(self):
        """Main thread: parse and dispatch user input commands."""
        self._print_help()
        while self.running:
            try:
                prompt()
                line = input().strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not line:
                continue

            parts = line.split(None, 2)
            cmd   = parts[0].lower()

            if cmd == "bid":
                if len(parts) != 3:
                    cprint(RED, "Usage: bid <item_id> <amount>")
                    continue
                try:
                    amount = float(parts[2])
                except ValueError:
                    cprint(RED, "Amount must be a number.")
                    continue
                self._send({"type": "BID", "item_id": parts[1], "amount": amount})

            elif cmd == "items":
                self._send({"type": "GET_ITEMS"})

            elif cmd == "chat":
                if len(parts) < 2:
                    cprint(RED, "Usage: chat <message>")
                    continue
                self._send({"type": "CHAT", "message": " ".join(parts[1:])})

            elif cmd == "help":
                self._print_help()

            elif cmd == "quit":
                cprint(YELLOW, "Disconnecting...")
                break

            else:
                cprint(RED, f"Unknown command '{cmd}'. Type 'help' for commands.")

    # ── Entry Point ──────────────────────────────────────────────────────────

    def run(self):
        """Connect, register, and start the send/receive loops."""
        cprint(BOLD, "\n══════════════════════════════════════════")
        cprint(BOLD, "   Online Auction Engine – Bidder Client  ")
        cprint(BOLD, "   CN Jackfruit Mini Project              ")
        cprint(BOLD, "══════════════════════════════════════════\n")

        try:
            self.connect()
        except ssl.SSLError as e:
            cprint(RED, f"[SSL ERROR] {e}")
            return
        except ConnectionRefusedError:
            cprint(RED, f"[ERROR] Could not connect to {self.host}:{self.port}. Is the server running?")
            return
        except Exception as e:
            cprint(RED, f"[ERROR] {e}")
            return

        # Get username
        while True:
            self.username = input(f"\n{BOLD}Enter your username: {RESET}").strip()
            if self.username:
                break
            cprint(RED, "Username cannot be empty.")

        # Register with server
        self._send({"type": "REGISTER", "username": self.username})

        # Start background receiver thread
        recv_thread = threading.Thread(
            target=self._receive_loop,
            name="Receiver",
            daemon=True,
        )
        recv_thread.start()

        # Give receiver a moment to print the welcome message
        time.sleep(0.3)

        # Main input loop (blocks until quit)
        self._command_loop()

        # Cleanup
        self.running = False
        try:
            self.conn.close()
        except Exception:
            pass
        cprint(GREEN, "Goodbye!")


# ─── Entry Point ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    HOST = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9999
    AuctionClient(HOST, PORT).run()
