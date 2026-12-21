# PS Local Controller (Android PWA + Windows ViGEmBus)

Aplikasi lokal (**100% offline**) untuk mengubah HP Android menjadi controller **PlayStation (DualShock 4)** atau **Xbox 360** di laptop Windows via kabel USB atau jaringan lokal, tanpa perlu build/install APK.

![Tampilan PS Local Controller](docs/Interface.jpeg)

## Fitur Utama
- **Deteksi Native Windows (`ViGEmBus`)**: Game PC mengenali HP sebagai controller asli (ikon `△ ○ ✕ □` otomatis muncul pada game yang mendukung DualShock 4, maupun mode Xbox 360 untuk game XInput).
- **Live Switch PS4 ↔ Xbox 360**: Bisa berpindah mode langsung dari layar HP untuk kompatibilitas game PC modern maupun game lama/XInput.
- **Mode 1 Player (`1P`) & 2 Player (`2P`)**: Main solo dengan 1 controller, atau aktifkan `2P` untuk bermain berdua menggunakan 2 HP secara bersamaan (lengkap dengan tukar slot `P1` ↔ `P2`).
- **Responsif untuk Berbagai Genre Game**: Latensi rendah (~4 ms via USB), *zero-delay button dispatch* (untuk aksi cepat seperti *parry/dodge*), D-Pad 8 arah *slide-friendly* (nyaman untuk *platformer/fighting*), dual analog stick + `L3/R3`, dan getar sentuh lokal.
- **Custom Layout & Size Editor (`EDIT`)**: Geser posisi dan atur ukuran (`60%`–`160%`) tiap tombol langsung dari layar HP; otomatis tersimpan di browser HP.

---

## Persiapan Awal (Sekali Saja)

Pastikan **Python 3.10+** sudah terinstall di Windows, lalu jalankan di PowerShell pada folder proyek ini:

```powershell
# 1. Buat virtual environment & install dependensi
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Install driver virtual controller ViGEmBus (izinkan UAC Administrator)
Start-Process ".\.venv\Lib\site-packages\vgamepad\win\vigem\install\x64\ViGEmBusSetup_x64.msi"
```

---

## Cara Pakai

### 1. Jalankan Server di Laptop
```powershell
.\.venv\Scripts\python.exe server.py
```
> Jika muncul pop-up **Windows Firewall**, klik **Allow**.

Opsi tambahan saat menjalankan server:
- `--pin` — aktifkan PIN acak 4 digit (atau `--pin 1234` untuk PIN custom) + *rate limit* 5x salah tebak; sangat disarankan saat main lewat Wi-Fi publik.
- `--players 2` — langsung mulai dalam mode 2 Player.
- `--mode xbox` — langsung mulai dalam mode Xbox 360.
- `--port 8765` — ganti port jika bentrok.
- `--debug` — tampilkan log input tombol & analog secara real-time di terminal.

### 2. Hubungkan HP Android

#### Cara A — USB Tethering (Paling Mudah, Tanpa Install ADB)
1. Colok kabel USB dari HP ke laptop.
2. Aktifkan **USB Tethering** di pengaturan Android.
3. Lihat alamat `USB / LAN` yang tercetak di terminal (contoh: `http://192.168.164.132:8765`).
4. Buka alamat tersebut di **Chrome HP** → tap **`FULL`** untuk layar penuh landscape.
5. *(Opsional)* Di menu Chrome HP, pilih **Add to Home screen** agar lain kali terbuka seperti aplikasi native.

#### Cara B — ADB Reverse (Opsional, Jika Punya `adb`)
1. Aktifkan *USB Debugging* di HP lalu jalankan di terminal:
   ```powershell
   adb reverse tcp:8765 tcp:8765
   ```
2. Buka `http://localhost:8765` di Chrome HP.

### 3. Main Berdua (Mode 2 Player / 2 HP)
1. Di HP pertama, tap tombol **`1P`** di pojok kanan atas hingga berubah menjadi **`2P`** (muncul badge **`P1`**).
2. Hubungkan HP kedua (via kabel USB kedua atau Wi-Fi lokal yang sama dengan laptop) dan buka URL server dari terminal.
3. HP kedua otomatis menjadi **`P2`** dan Windows langsung mendeteksi controller kedua.
4. Tap **`P1`/`P2`** jika ingin menukar slot player. Tap **`2P`** lagi untuk kembali ke mode **`1P`** (controller ke-2 otomatis dicabut dari Windows).

---

## Panduan Tombol di Bar Atas HP

| Tombol | Fungsi |
|---|---|
| **`1P` / `2P`** | Beralih antara mode 1 Player dan 2 Player. |
| **`P1` / `P2`** | *(Muncul saat mode `2P`)* Menukar slot Player 1 ↔ Player 2. |
| **`EDIT`** | Masuk mode atur tata letak: seret tombol untuk memindah posisi, pakai slider **Ukuran** (`60%`–`160%`), lalu tap **`DONE`** (atau **`RESET`** untuk kembali ke default). |
| **`PS4` / `XBOX`** | Ganti emulasi controller secara live antara DualShock 4 dan Xbox 360. |
| **`VIB`** | Nyalakan/matikan getar sentuh lokal saat tombol ditekan. |
| **`FULL`** | Masuk/keluar mode Fullscreen Landscape. |

---

## Verifikasi & Tips Game
- **Cek di Windows (`joy.cpl`):** Tekan `Win + R` → ketik `joy.cpl` → Enter → klik **Wireless Controller** → **Properties** → tab **Test**. Pastikan jendela *Properties* sedang **diklik fokus** agar indikator bergerak.
- **Game dengan Dukungan DualShock 4:** Gunakan mode **`PS4`** (default) agar ikon PlayStation otomatis muncul. Jika kontrol di dalam game masih di keyboard, buka *Settings → Controls/Input* lalu ganti ke **Controller**.
- **Game Steam & Non-Steam (XInput):** Umumnya langsung dikenali via Steam Input di mode **`PS4`**. Untuk game PC lama atau non-Steam yang hanya mendukung XInput, cukup tap tombol **`PS4`** di pojok kanan atas HP untuk beralih ke mode **`XBOX`**.

---

## Keamanan & Privasi
- **100% Lokal & Offline:** Tidak mengirim data ke internet, tanpa server luar/CDN, dan hanya melayani input controller selama `server.py` dijalankan.
- **Aman untuk Anti-Cheat Game:** `ViGEmBus` adalah driver virtual controller standar Windows (tidak menyuntik memori/proses game).
- **Perhatian di Wi-Fi Publik (Kampus / Kafe):** Secara default server bind ke `0.0.0.0:8765` tanpa PIN agar praktis di jaringan pribadi.
  - **Jika main lewat Wi-Fi publik**, selalu nyalakan dengan `--pin`:
    ```powershell
    .\.venv\Scripts\python.exe server.py --pin
    ```
    Server akan mencetak PIN acak 4 digit di terminal (dengan *rate limit* maksimal 5x salah tebak per menit) dan layar HP akan meminta PIN sebelum terhubung.
  - **Jika pakai ADB Reverse**, kunci ke localhost saja (paling aman karena trafik tidak lewat Wi-Fi):
    ```powershell
    .\.venv\Scripts\python.exe server.py --host 127.0.0.1
    ```
  - **Jika pakai USB Tethering di tempat umum**, bind khusus ke IP USB Tethering saja (contoh `--host 192.168.164.132`).
  - Selalu hentikan server (`Ctrl+C`) setelah selesai bermain.

## Catatan untuk iPhone / iOS
Aplikasi berbasis Web App sehingga tetap bisa dibuka di **Safari iPhone/iPad** lewat Wi-Fi lokal/Hotspot yang sama. Karena keterbatasan Safari iOS, gunakan **Share → Add to Home Screen** untuk tampilan layar penuh (tombol `FULL` dan getar `VIB` hanya didukung di Android Chrome).

## Troubleshooting Singkat
- **Di HP `Connected`, tapi indikator `joy.cpl` diam:**
  1. Klik dulu jendela *Wireless Controller properties* agar aktif/fokus.
  2. Pastikan URL di HP sama persis dengan IP terbaru yang tercetak di terminal (IP USB Tethering bisa berubah tiap kali kabel dicabut-pasang) dan tidak ada terminal lama yang masih menjalankan `server.py`.
  3. Jalankan `.\.venv\Scripts\python.exe server.py --debug` untuk memastikan log `[WS] Connected` dan `[IN]` muncul saat tombol ditekan.
- **Halaman tidak bisa dibuka di HP:** Pastikan Windows Firewall mengizinkan Python di port `8765`, dan HP berada di jaringan/USB Tethering yang sama dengan laptop.

## Menjalankan Unit Test
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
