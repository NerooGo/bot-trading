# 🔬 Tutorial: Backtest dengan Data MT5 Nyata

Panduan lengkap cara menjalankan backtest AI Trading Bot menggunakan data historis dari MetaTrader 5.

---

## Persiapan Sebelum Mulai

### 1. Pastikan MetaTrader 5 sudah terbuka dan login

- Buka aplikasi **MetaTrader 5** di Windows
- Login ke akun broker (Demo atau Real)
- Pastikan status bar di pojok kanan bawah MT5 menunjukkan **Connected**

### 2. Aktifkan Algo Trading di MT5

Di MT5 → **Tools** → **Options** → Tab **Expert Advisors**:
- ✅ Centang: **Allow automated trading**
- ✅ Centang: **Allow DLL imports**
- Klik OK

### 3. Tambahkan simbol ke Market Watch

Di MT5 → **View** → **Market Watch** (atau tekan Shift+M):
- Klik kanan di area Market Watch
- Pilih **Show All** atau cari simbol satu per satu:
  - `XAUUSD` (Gold)
  - `EURUSD`
  - `GBPUSD`
  - `USDJPY`

> ⚠️ Jika simbol tidak ada, tanyakan ke broker. Beberapa broker memakai suffix seperti `EURUSDm` atau `XAUUSD.`

### 4. Sinkronisasi data historis di MT5

Untuk setiap pair yang mau di-backtest:
- Di Market Watch, **double-click** simbol → chart terbuka
- Ubah timeframe ke **M15** (atau timeframe yang akan dipakai)
- Scroll chart ke kiri sejauh mungkin hingga data berhenti meluas → ini memastikan MT5 sudah memuat semua data historis dari server

Ulangi untuk setiap pair dan timeframe.

---

## Cara Menjalankan Backtest

### Langkah 1 — Install dependency

```bash
pip install MetaTrader5
pip install -r requirements.txt
```

### Langkah 2 — Pastikan file .env sudah diisi (opsional untuk backtest)

Untuk backtest, MT5 cukup terbuka dan login. File `.env` diperlukan jika MT5 minta login ulang:

```env
MT5_LOGIN=12345678
MT5_PASSWORD=password_anda
MT5_SERVER=NamaServer-Demo
```

### Langkah 3 — Jalankan backtest

**Backtest semua pair (default: M15, 3 tahun):**
```bash
python run_backtest_mt5.py
```

**Backtest pair tertentu:**
```bash
python run_backtest_mt5.py --pair EURUSD
python run_backtest_mt5.py --pair XAUUSD
```

**Tentukan timeframe:**
```bash
python run_backtest_mt5.py --tf H1
python run_backtest_mt5.py --tf M5
python run_backtest_mt5.py --pair EURUSD --tf H1 --years 5
```

**Semua opsi:**
```bash
python run_backtest_mt5.py --pair ALL --tf M15 --years 3 --balance 10000
```

| Parameter | Keterangan | Default |
|-----------|-----------|---------|
| `--pair` | Simbol pair atau ALL | ALL |
| `--tf` | Timeframe: M1 M5 M15 M30 H1 H4 D1 | M15 |
| `--years` | Jumlah tahun data | 3 |
| `--balance` | Modal awal simulasi (USD) | 10000 |

---

## Contoh Output

```
======================================================================
  🔬  AI TRADING BOT — BACKTEST DENGAN DATA MT5 NYATA
======================================================================
  Pair      : XAUUSD | EURUSD | GBPUSD | USDJPY
  Timeframe : M15
  Periode   : 3 tahun
  Modal     : $10,000
======================================================================

✅  Terhubung ke MT5
    Broker  : Exness Technologies Ltd
    Server  : Exness-MT5Real8
    Login   : 12345678
    Balance : 1,000.00 USD

📊  [XAUUSD] Mengambil data dari MT5...
  ⏬  Download XAUUSD M15 | 2022-06-01 → 2025-06-01
  ✅  52,416 candles | 2022-06-01 – 2025-05-31
   Menjalankan backtest 52,416 candles...

============================================================
  HASIL BACKTESTING: XAUUSD
============================================================
  Periode    : 2022-06-01 - 2025-05-31
  Total Trade: 847
  Win / Loss : 523 / 324
  Winrate    : 61.75%
------------------------------------------------------------
  Total Return   : $3,241.50
  Profit Factor  : 1.87
  Max Drawdown   : 12.3%
  Sharpe Ratio   : 1.42
------------------------------------------------------------
  Avg Win    : $18.50
  Avg Loss   : $-12.30
  Best Trade : $95.20
  Worst Trade: $-48.70
============================================================
   💾  Trade list tersimpan → data/backtest_mt5_XAUUSD_M15.csv
```

---

## Hasil Tersimpan di Mana?

Setelah backtest selesai:

| File | Isi |
|------|-----|
| `data/backtest_mt5_EURUSD_M15.csv` | Semua trade: entry, exit, profit, dll |
| `data/backtest_mt5_XAUUSD_M15.csv` | Trade list XAUUSD |
| `logs/backtest_mt5.log` | Log lengkap proses backtest |

File CSV bisa dibuka di Excel untuk analisis lebih lanjut.

---

## Cara Baca Hasil Backtest

| Metrik | Arti | Target Bagus |
|--------|------|-------------|
| **Winrate** | % trade yang profit | ≥ 55% |
| **Profit Factor** | Total profit ÷ total loss | ≥ 1.5 |
| **Max Drawdown** | Penurunan equity terbesar | ≤ 20% |
| **Sharpe Ratio** | Return vs risiko (annualized) | ≥ 1.0 |
| **Total Return** | Keuntungan bersih dari $10,000 | Positif |

---

## Pilihan Timeframe dan Efeknya

| Timeframe | Jumlah Candle (3 thn) | Kecepatan | Cocok untuk |
|-----------|----------------------|-----------|-------------|
| M5 | ~225,000 | Lambat | Signal frekuensi tinggi |
| M15 | ~75,000 | **Sedang** ← Rekomendasi | Balance sinyal vs noise |
| H1 | ~18,000 | Cepat | Trend following |
| H4 | ~4,500 | Sangat cepat | Swing trading |

**Rekomendasi: mulai dengan M15** karena cocok dengan strategi SMC + AI yang ada di bot ini.

---

## Troubleshooting

### ❌ "Library MetaTrader5 tidak terinstall"
```bash
pip install MetaTrader5
# Hanya bisa di Windows!
```

### ❌ "mt5.initialize() gagal"
- Pastikan **MetaTrader 5 sudah terbuka** dan **login** di PC
- Jalankan terminal/CMD sebagai **Administrator**
- Pastikan tidak ada dua instance MT5 yang terbuka bersamaan

### ❌ "Simbol tidak tersedia di broker"
- Di MT5, buka **Market Watch** → klik kanan → **Show All**
- Cari simbol yang muncul. Beberapa broker pakai nama berbeda:
  - `XAUUSD` → bisa jadi `XAUUSD.` atau `GOLD`
  - `EURUSD` → bisa jadi `EURUSDm` (broker cent)
- Update nama di `config.py` → `TRADING_PAIRS`

### ❌ "MT5 tidak mengembalikan data" / data terlalu sedikit
- Di MT5, buka chart pair tersebut di timeframe yang diinginkan
- Scroll kiri sampai ujung untuk memuat data historis dari server
- Tunggu 1-2 menit hingga loading selesai, lalu jalankan backtest ulang

### ❌ Error di non-Windows
MetaTrader5 Python library hanya tersedia di Windows. Di Linux/Mac, gunakan:
```bash
python run_backtest.py   # pakai data simulasi
```
atau jalankan via **Wine** / **VM Windows**.

---

## Alur Lengkap

```
1. Buka MT5 → Login broker
2. Aktifkan Algo Trading (Tools > Options > Expert Advisors)
3. Tambahkan simbol ke Market Watch
4. Buka chart tiap pair di timeframe M15, scroll kiri (sinkronisasi data)
5. Kembali ke terminal Python
6. python run_backtest_mt5.py --tf M15 --years 3
7. Cek hasil di layar + file data/backtest_mt5_*.csv
```

---

## Tips Optimasi Backtest

- **Mulai dari H1** untuk tes cepat, lalu turun ke M15 untuk detail
- **Gunakan 3-5 tahun** data agar mencakup berbagai kondisi pasar (trending, sideways, volatile)
- **Bandingkan pair**: jika EURUSD winrate 65% tapi GBPUSD hanya 45%, pertimbangkan hapus GBPUSD dari `TRADING_PAIRS` di `config.py`
- **Setelah backtest bagus**, jalankan bot di akun **demo** minimal 2 minggu sebelum real trading

---

*Tutorial ini bagian dari proyek ai_trading_bot_optimized*
