# Build Your Own Web Server

Mini HTTP web server yang kubangun dari nol dengan Python 3 — raw socket,
tanpa `http.server`, tanpa framework, tanpa dependensi eksternal.
Terinspirasi dari [build-your-own-x](https://github.com/codecrafters-io/build-your-own-x):
cara terbaik memahami sesuatu adalah membangunnya sendiri.

Halaman yang disajikan server ini menjelaskan dirinya sendiri, lengkap dengan
demo POST yang bisa dicoba langsung dari browser.

## Cara menjalankan

```bash
python3 server.py          # jalan di http://localhost:8000
python3 server.py 3000     # atau pilih port sendiri
```

Buka `http://localhost:8000` di browser. Tekan `Ctrl+C` untuk berhenti.
Tidak ada yang perlu di-install — cukup Python 3.

## Endpoint

| Method | Path | Keterangan |
| --- | --- | --- |
| GET | `/` | Landing page (`public/index.html`) |
| GET | `/<file>` | File statis dari folder `public/` dengan MIME type yang benar |
| GET | `/api/hello` | JSON sapaan |
| POST | `/api/echo` | Mengembalikan body yang kamu kirim sebagai JSON |
| HEAD | path apa pun | Header saja, tanpa body |

Contoh:

```bash
curl localhost:8000/api/hello
curl -X POST localhost:8000/api/echo \
  -H 'Content-Type: application/json' \
  -d '{"pesan": "halo"}'
```

## Bagaimana HTTP bekerja di kode ini

HTTP sebenarnya cuma teks di atas koneksi TCP. Satu request dari browser
bentuknya seperti ini:

```
GET /index.html HTTP/1.1
Host: localhost:8000
User-Agent: ...

```

Server ini menangani semuanya sendiri di `server.py`:

1. **Terima koneksi** — `socket` listening di port pilihan; setiap koneksi
   masuk ditangani thread sendiri supaya pengunjung tidak antre.
2. **Baca sampai baris kosong** — header HTTP diakhiri `\r\n\r\n`.
   Server membaca byte dari socket sampai penanda itu ketemu.
3. **Parse request line** — baris pertama dipecah jadi method, path, dan
   versi HTTP: `GET`, `/index.html`, `HTTP/1.1`.
4. **Parse headers** — baris berikutnya berbentuk `Nama: nilai`, disimpan
   sebagai dict dengan kunci lowercase.
5. **Baca body** — kalau ada header `Content-Length`, server membaca tepat
   sejumlah byte itu. Di sinilah POST membawa datanya.
6. **Routing** — path dicocokkan: `/api/hello`, `/api/echo`, atau file
   statis dari `public/`. Path di-`resolve()` lalu dicek tetap berada di
   dalam `public/`, supaya `GET /../server.py` (path traversal) ditolak 404.
7. **Tulis response** — status line, headers (`Content-Type`,
   `Content-Length`, `Connection: close`), baris kosong, lalu body.
   Semuanya dirakit sebagai byte dan dikirim lewat socket.

## Struktur proyek

```
build-your-own-web-server/
├── server.py            # seluruh server: socket, parser, routing
├── public/
│   ├── index.html       # landing page + demo fetch ke /api/echo
│   ├── 404.html         # halaman tidak ditemukan
│   └── style.css        # contoh file statis kedua (MIME text/css)
└── tests/
    └── test_server.py   # 8 test otomatis pakai socket asli
```

## Test

```bash
python3 -m unittest discover -s tests -v
```

Test menjalankan server di port bebas lalu menembaknya dengan request
mentah lewat socket: GET `/`, 404, path traversal diblokir (termasuk versi
URL-encoded `%2e%2e`), POST echo, `/api/hello`, HEAD tanpa body, MIME type
CSS, dan method yang tidak didukung (405).

## Yang kupelajari

- HTTP itu teks biasa; framework hanya menyembunyikan parsing-nya.
- `Content-Length` menentukan di mana body berakhir — salah hitung,
  koneksi menggantung.
- Keamanan path traversal: jangan pernah percaya path dari klien;
  resolve dulu, baru cek masih di dalam folder yang diizinkan.
- Satu thread per koneksi cukup untuk server belajar; server sungguhan
  memakai event loop atau thread pool.
- `Connection: close` membuat hidup sederhana: satu request, satu
  response, tutup. Keep-alive itu optimasi, bukan keharusan.

## Roadmap

- [ ] Keep-alive (banyak request dalam satu koneksi)
- [ ] Query string parsing untuk endpoint API
- [ ] Range request untuk file besar
- [ ] HTTPS dengan modul `ssl`
- [ ] Logging ke file + format yang rapi

## Lisensi

MIT — lihat [LICENSE](LICENSE).

Dibangun oleh **Ady Shinyo**.
