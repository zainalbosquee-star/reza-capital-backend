# REZA CAPITAL — Backend Starter

## Isi versi awal
- `/health`: pemeriksaan server.
- `/api/status`: status koneksi.
- `/api/team`: daftar enam karyawan.
- `/api/task-preview`: pratinjau tugas.

## Batasan
Ini baru backend prototipe. Belum terhubung ke cTrader, belum mengambil harga live, dan belum memanggil AI. Tidak ada fungsi membuka, mengubah, atau menutup transaksi.

## Panduan deploy dari Android
1. Ekstrak ZIP di perangkat.
2. Buat repository GitHub bernama `reza-capital-backend`.
3. Upload semua file di dalam folder ini ke repository. Jangan upload `.env`.
4. Buka Render, pilih New > Web Service, lalu hubungkan repository tadi.
5. Pastikan build command `pip install -r requirements.txt`.
6. Pastikan start command `uvicorn main:app --host 0.0.0.0 --port $PORT`.
7. Deploy. Buka alamat layanan ditambah `/health`. Jika tampil `{"status":"ok",...}`, backend dasar berjalan.

## Biaya
Paket ini disiapkan untuk uji coba pada free tier bila tersedia. Hosting gratis bisa tidur otomatis atau memiliki batas pemakaian. Jangan setujui upgrade berbayar tanpa memeriksa biayanya.

## Keamanan
- Jangan unggah Client Secret, access token, refresh token, password, OTP, atau file `.env` ke GitHub.
- Jangan simpan rahasia di HTML.
- Setelah aplikasi cTrader Active, gunakan scope `accounts` saja.
- Backend ini sengaja tidak menyediakan eksekusi trading.
