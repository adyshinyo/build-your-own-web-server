#!/usr/bin/env python3
"""Mini HTTP web server dari nol — raw socket, tanpa framework.

Belajar cara HTTP benar-benar bekerja: terima koneksi TCP, baca byte,
parse request line + headers + body sendiri, lalu tulis response sendiri.

Jalankan:  python3 server.py [port]     (default 8000)
"""

import json
import mimetypes
import socket
import sys
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "public"
MAX_HEADER_BYTES = 64 * 1024
MAX_BODY_BYTES = 1 * 1024 * 1024

STATUS_TEXT = {
    200: "OK",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
    413: "Payload Too Large",
    500: "Internal Server Error",
}


class Request:
    """Hasil parsing satu HTTP request."""

    def __init__(self, method, target, version, headers, body):
        self.method = method
        self.target = target
        self.version = version
        self.headers = headers  # dict, kunci lowercase
        self.body = body

    @property
    def path(self):
        return unquote(urlparse(self.target).path)


def parse_request(conn):
    """Baca dan parse satu request dari socket.

    Return Request, atau None kalau koneksi ditutup klien.
    Raise ValueError kalau request tidak valid.
    """
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            return None  # klien menutup koneksi
        data += chunk
        if len(data) > MAX_HEADER_BYTES:
            raise ValueError("header terlalu besar")

    head, _, rest = data.partition(b"\r\n\r\n")
    lines = head.decode("iso-8859-1").split("\r\n")

    # Request line: "GET /index.html HTTP/1.1"
    parts = lines[0].split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/"):
        raise ValueError(f"request line tidak valid: {lines[0]!r}")
    method, target, version = parts

    # Headers: "Nama: nilai" per baris
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        name, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"header tidak valid: {line!r}")
        headers[name.strip().lower()] = value.strip()

    # Body: baca tepat Content-Length byte
    length = int(headers.get("content-length", "0") or 0)
    if length < 0 or length > MAX_BODY_BYTES:
        raise ValueError("content-length tidak valid")
    body = rest
    while len(body) < length:
        chunk = conn.recv(min(4096, length - len(body)))
        if not chunk:
            break
        body += chunk
    body = body[:length]

    return Request(method.upper(), target, version, headers, body)


def build_response(status, body=b"", content_type="text/html; charset=utf-8",
                   extra_headers=None, head_only=False):
    """Rakit HTTP response sebagai byte, siap dikirim ke socket."""
    if isinstance(body, str):
        body = body.encode("utf-8")
    lines = [
        f"HTTP/1.1 {status} {STATUS_TEXT.get(status, '')}",
        f"Content-Type: {content_type}",
        f"Content-Length: {len(body)}",
        "Server: build-your-own-web-server",
        "Connection: close",
    ]
    for name, value in (extra_headers or {}).items():
        lines.append(f"{name}: {value}")
    head = ("\r\n".join(lines) + "\r\n\r\n").encode("iso-8859-1")
    return head if head_only else head + body


def json_response(status, payload, head_only=False):
    return build_response(status, json.dumps(payload, ensure_ascii=False),
                          "application/json; charset=utf-8",
                          head_only=head_only)


def not_found(head_only=False):
    page = PUBLIC_DIR / "404.html"
    if page.is_file():
        return build_response(404, page.read_bytes(), head_only=head_only)
    return build_response(404, "<h1>404 — Tidak ditemukan</h1>",
                          head_only=head_only)


def serve_static(path, head_only=False):
    """Sajikan file dari public/, dengan perlindungan path traversal."""
    relative = path.lstrip("/")
    candidate = (PUBLIC_DIR / relative).resolve()

    # Path traversal: hasil resolve harus tetap di dalam public/
    if candidate != PUBLIC_DIR and PUBLIC_DIR not in candidate.parents:
        return not_found(head_only)

    if candidate.is_dir():
        candidate = candidate / "index.html"
    if not candidate.is_file():
        return not_found(head_only)

    mime, _ = mimetypes.guess_type(candidate.name)
    return build_response(200, candidate.read_bytes(),
                          mime or "application/octet-stream",
                          head_only=head_only)


def handle(request):
    """Routing sederhana: kembalikan byte response untuk satu request."""
    head_only = request.method == "HEAD"
    path = request.path

    if path == "/api/hello":
        if request.method not in ("GET", "HEAD"):
            return json_response(405, {"error": "method tidak diizinkan"})
        return json_response(200, {
            "pesan": "Halo dari server buatan sendiri!",
            "server": "build-your-own-web-server",
            "method": request.method,
            "path": path,
        }, head_only=head_only)

    if path == "/api/echo":
        if request.method != "POST":
            return json_response(405, {"error": "pakai POST untuk /api/echo"})
        try:
            diterima = json.loads(request.body or b"null")
        except (ValueError, UnicodeDecodeError):
            diterima = request.body.decode("utf-8", errors="replace")
        return json_response(200, {"kamu_mengirim": diterima})

    if request.method in ("GET", "HEAD"):
        return serve_static(path, head_only=head_only)

    return json_response(405, {"error": f"method {request.method} tidak didukung"})


def handle_connection(conn, addr):
    try:
        conn.settimeout(10)
        try:
            request = parse_request(conn)
        except ValueError as exc:
            conn.sendall(json_response(400, {"error": str(exc)}))
            return
        if request is None:
            return
        print(f"{addr[0]}:{addr[1]}  {request.method} {request.target}")
        conn.sendall(handle(request))
    except (ConnectionError, socket.timeout, OSError):
        pass  # klien pergi di tengah jalan; bukan masalah server
    except Exception:
        try:
            conn.sendall(json_response(500, {"error": "kesalahan internal"}))
        except OSError:
            pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def create_server(port, host=""):
    """Buat listening socket. Port 0 = port bebas (untuk testing)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(128)
    return sock


def serve(sock):
    while True:
        conn, addr = sock.accept()
        thread = threading.Thread(target=handle_connection,
                                  args=(conn, addr), daemon=True)
        thread.start()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    port = int(argv[0]) if argv else 8000
    sock = create_server(port)
    print(f"Server jalan di http://localhost:{port}  (Ctrl+C untuk berhenti)")
    try:
        serve(sock)
    except KeyboardInterrupt:
        print("\nServer berhenti. Sampai jumpa!")
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
