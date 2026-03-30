"""
generate_certs.py
-----------------
Generates a self-signed SSL certificate and private key for the Auction Server.
Run this ONCE before starting the server.

Usage:
    python generate_certs.py
"""

import subprocess
import os
import sys


def generate_certs(cert_file="server.crt", key_file="server.key"):
    """Generate a self-signed SSL certificate and private key."""
    if os.path.exists(cert_file) and os.path.exists(key_file):
        print(f"[INFO] Certificates already exist: {cert_file}, {key_file}")
        print("[INFO] Delete them and re-run if you want fresh certificates.")
        return

    print("[*] Generating self-signed SSL certificate (RSA 2048-bit)...")

    cmd = [
        "openssl", "req",
        "-x509",
        "-newkey", "rsa:2048",
        "-keyout", key_file,
        "-out", cert_file,
        "-days", "365",
        "-nodes",
        "-subj", "/C=IN/ST=Karnataka/L=Bangalore/O=AuctionServer/CN=localhost"
    ]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"[✓] Certificate generated : {cert_file}")
        print(f"[✓] Private key generated : {key_file}")
        print("\n[NOTE] These are self-signed certificates for development/testing.")
        print("       Never use self-signed certs in production.")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] openssl command failed:\n{e.stderr}")
        sys.exit(1)
    except FileNotFoundError:
        print("[ERROR] 'openssl' is not installed or not in PATH.")
        print("        Install it: sudo apt install openssl  (Linux)")
        sys.exit(1)


if __name__ == "__main__":
    generate_certs()
