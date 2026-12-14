"""Test otomatis: jalankan server di port bebas, lalu tembak pakai socket asli.

Jalankan dari root proyek:  python3 -m unittest discover -s tests -v
"""

import json
import socket
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


def raw_request(port, request_bytes):
    """Kirim request mentah, baca response sampai koneksi ditutup."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall(request_bytes)
        chunks = []
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


def split_response(raw):
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("iso-8859-1").split("\r\n")
    status = int(lines[0].split(" ")[1])
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    return status, headers, body


class WebServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sock = server.create_server(0, host="127.0.0.1")  # port bebas
        cls.port = cls.sock.getsockname()[1]
        cls.thread = threading.Thread(target=server.serve, args=(cls.sock,),
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.sock.close()

    def get(self, path, method="GET"):
        raw = raw_request(self.port,
                          f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n\r\n"
                          .encode())
        return split_response(raw)

    def test_get_index(self):
        status, headers, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"dari nol", body)
        self.assertTrue(headers["content-type"].startswith("text/html"))

    def test_404(self):
        status, _, body = self.get("/halaman-yang-tidak-ada")
        self.assertEqual(status, 404)
        self.assertIn(b"404", body)

    def test_path_traversal_diblokir(self):
        for path in ("/../server.py", "/%2e%2e/server.py",
                     "/../../etc/passwd"):
            status, _, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"socket", body)

    def test_post_echo(self):
        payload = json.dumps({"pesan": "halo"}).encode()
        raw = raw_request(self.port, (
            b"POST /api/echo HTTP/1.1\r\nHost: localhost\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: " + str(len(payload)).encode() + b"\r\n\r\n"
            + payload))
        status, headers, body = split_response(raw)
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("application/json"))
        self.assertEqual(json.loads(body), {"kamu_mengirim": {"pesan": "halo"}})

    def test_api_hello(self):
        status, _, body = self.get("/api/hello")
        self.assertEqual(status, 200)
        self.assertIn("pesan", json.loads(body))

    def test_head_tanpa_body(self):
        status, headers, body = self.get("/", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers["content-length"]), 0)

    def test_mime_type_css(self):
        status, headers, _ = self.get("/style.css")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/css"))

    def test_method_tidak_didukung(self):
        status, _, _ = self.get("/", method="DELETE")
        self.assertEqual(status, 405)


if __name__ == "__main__":
    unittest.main()
