# Mini PhoneBox

Panel kontrol laptop sederhana berbasis Python (Flask) dan HTML/CSS/JS yang bisa diakses dari HP melalui jaringan Wi-Fi lokal.

## Fitur Saat Ini (v0.1)
- Memantau penggunaan CPU dan RAM secara berkala
- Tombol shortcut untuk membuka Browser, Explorer, Notepad, dan Kalkulator

## Cara Menjalankan (Windows)
```bash
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
python app.py
```

Cek alamat IPv4 laptop dengan perintah `ipconfig`, lalu buka `http://<IP-LAPTOP>:5000` dari browser HP yang berada di jaringan Wi-Fi yang sama.