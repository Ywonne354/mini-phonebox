# Mini PhoneBox

Panel kontrol lokal berbasis web untuk memantau laptop Windows dan mengontrol **OBS Studio** langsung dari HP Android — terinspirasi dari fungsi deck kontrol sederhana, ringan tanpa *preview* video, dan mendukung koneksi kabel USB (`adb reverse`) maupun Wi-Fi lokal.

## Fitur Utama (v0.3)

- **Monitoring Sistem Laptop Real-time:** Membaca penggunaan CPU (via *background thread* `psutil.cpu_percent(interval=1)`) dan pemakaian RAM (persentase serta GB).
- **Kontrol Rekaman OBS:** Mulai/stop rekaman, jeda/lanjutkan (*pause/resume*), indikator status (`SIAGA`, `MEREKAM`, `DIJEDA`), dan *timecode* aktif.
- **Pindah Scene:** Menampilkan daftar *scene* dari OBS dan mengganti *scene* aktif di panel **Program**.
- **Kontrol Audio Mixer:** *Mute/unmute* cepat untuk `Mic/Aux` dan `Desktop Audio`.
- **Shortcut Windows:** Membuka cepat File Explorer, Task Manager, Notepad, dan Kalkulator.
- **Launcher 1-Klik:** File `start_phonebox.bat` untuk otomatis meneruskan port `5000` lewat USB (`adb reverse`), mengaktifkan `.venv`, dan menjalankan server Flask.
- **Antarmuka Modular:** Dipisah menjadi HTML, CSS (*dark navy* `#000c31` dengan aksen emas `#e5b84b` dan efek bintang CSS murni), dan JavaScript tanpa *framework frontend*.

## Arsitektur

```text
HP Android (Chrome)
   │  USB (adb reverse tcp:5000) atau Wi-Fi LAN
   ▼
Server Flask (app.py :5000) ──► psutil (CPU/RAM) & os.startfile (Shortcut)
   │  OBS WebSocket (Port 4455)
   ▼
OBS Studio (Rekaman, Scene, Audio Mixer)
```

## Struktur Proyek

```text
mini-phonebox/
├── static/
│   ├── script.js
│   └── style.css
├── templates/
│   └── index.html
├── .env.example
├── .gitignore
├── app.py
├── README.md
├── requirements.txt
└── start_phonebox.bat
```

## Kebutuhan

- Windows dengan **Python 3**
- **OBS Studio** dengan WebSocket Server aktif (port `4455`, diuji pada OBS Studio 33.0.3)
- **Android SDK Platform-Tools (`adb`)** jika ingin memakai jalur kabel USB
- Kabel data USB (atau Wi-Fi lokal yang sama antara laptop dan HP)

## Instalasi & Konfigurasi

1. **Clone repositori:**
   ```bash
   git clone [https://github.com/Yvonne354/mini-phonebox.git](https://github.com/Yvonne354/mini-phonebox.git)
   cd mini-phonebox
   ```

2. **Buat dan aktifkan virtual environment, lalu pasang dependensi:**
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Aktifkan WebSocket di OBS Studio:**
   Buka **Tools → WebSocket Server Settings**, centang **Enable WebSocket server**, atur *password*, lalu klik **Apply → OK**.

4. **Buat file `.env` dari `.env.example`:**
   Salin `.env.example` menjadi `.env`, lalu isi sesuai pengaturan OBS Studio milikmu (jangan pernah mengunggah `.env` ke GitHub):
   ```env
   OBS_HOST=127.0.0.1
   OBS_PORT=4455
   OBS_PASSWORD=password_obs_kamu
   OBS_MIC_NAME=Mic/Aux
   OBS_DESKTOP_NAME=Desktop Audio
   ```
   *(Jika password mengandung simbol khusus seperti `#`, bungkus dengan tanda kutip tunggal `'...'`.)*

## Cara Menjalankan

### Opsi 1: Launcher 1-Klik (Disarankan)
1. Pastikan **OBS Studio** sudah terbuka.
2. *(Untuk mode kabel)* Hubungkan HP Android dengan **Debugging USB** aktif.
3. Klik dua kali **`start_phonebox.bat`**.
4. Buka **`http://127.0.0.1:5000`** di browser HP (via kabel USB) atau laptop.

### Opsi 2: Manual via Terminal
```cmd
.venv\Scripts\activate
adb reverse tcp:5000 tcp:5000
python app.py
```

### Akses via Wi-Fi Lokal
Jika tidak memakai kabel USB, cek IPv4 laptop menggunakan perintah `ipconfig`, lalu buka `http://<IPv4-LAPTOP>:5000` di browser HP pada jaringan Wi-Fi yang sama.

## Endpoint API

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| `GET` | `/api/status` | Mengambil data CPU/RAM, status rekaman, daftar scene, dan status mute audio |
| `POST` | `/api/obs/record` | Kontrol rekaman (`toggle`, `start`, `stop`, `pause`) |
| `POST` | `/api/obs/scene` | Berpindah *program scene* di OBS |
| `POST` | `/api/obs/audio/toggle` | *Mute/unmute* input audio (`mic` atau `desktop`) |
| `POST` | `/api/shortcut/<name>` | Menjalankan *shortcut* Windows (`explorer`, `taskmgr`, `notepad`, `calc`) |

## Catatan Troubleshooting

- **Tombol Jeda tidak berfungsi:** Pastikan rekaman sedang aktif dan *Video Encoder* di **Settings → Output → Recording** tidak memakai `(Use stream encoder)` / `Same as stream` (gunakan *encoder* spesifik seperti `AMD HW H.264 (AVC)` atau `x264`).
- **`OBSSDKError: failed to identify client`:** Password di `.env` belum cocok dengan OBS Studio, atau server belum di-*restart* setelah mengubah `.env`.
- **HP via kabel menampilkan offline:** Pastikan yang dibuka di Chrome HP adalah `http://127.0.0.1:5000` (bukan IP Wi-Fi lama) dan `adb reverse tcp:5000 tcp:5000` aktif setelah kabel terhubung.

## Roadmap

- [x] **v0.1:** Fondasi Flask, GitHub, monitoring sistem dasar, dan `.env`
- [x] **v0.2:** Kontrol OBS WebSocket, *background thread* CPU, tema luar angkasa, dan tes USB `adb reverse`
- [x] **v0.3:** Pemisahan `static/script.js`, launcher `start_phonebox.bat`, dan dokumentasi `README.md`
- [ ] **v0.4:** Mode layar penuh PWA (*manifest*, ikon, *wake lock*) dan opsi APK Android
- [ ] **v0.5 – v1.0:** Kontrol *Studio Mode*, *volume slider*, *shortcut* produktivitas tambahan, dan keamanan akses Wi-Fi