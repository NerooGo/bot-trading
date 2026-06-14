# 🤖 AI Trading Bot - Forex Otomatis dengan MT5

Bot trading otomatis yang menggunakan kombinasi **Smart Money Concept (SMC)**, **Price Action**, **Trend Following**, dan **Machine Learning** untuk trading Forex di MetaTrader 5.

---

## 📋 Fitur Utama

| Fitur | Deskripsi |
|-------|-----------|
| **Multi-Pair** | XAUUSD, EURUSD, GBPUSD, USDJPY |
| **SMC Analysis** | BOS, ChoCH, Liquidity Grab, Order Block |
| **AI Filter** | XGBoost ML model, confidence scoring 0-100% |
| **Risk Management** | 1% risk/trade, SL/TP otomatis, Trailing Stop, Break Even |
| **Dashboard Web** | Real-time equity curve, winrate trend, posisi aktif |
| **Backtesting** | Uji strategi dengan data historis 3 tahun |
| **Database** | SQLite/PostgreSQL untuk histori trade + AI training |

---

## 🗂️ Struktur Project

```
ai_trading_bot/
│
├── main.py              # Entry point utama
├── config.py            # Konfigurasi terpusat
├── mt5_connector.py     # Koneksi MetaTrader 5
├── signal_generator.py  # Generator sinyal (SMC + TA)
├── ai_model.py          # Model Machine Learning
├── risk_management.py   # Manajemen risiko
├── trade_executor.py    # Eksekusi trade
├── dashboard.py         # Dashboard Flask
├── database.py          # Handler database
├── backtester.py        # Modul backtesting
│
├── models/              # Model AI tersimpan
├── data/                # Database SQLite
├── logs/                # File log
├── screenshots/         # Screenshot chart
├── templates/           # HTML dashboard
│   └── dashboard.html
├── static/              # CSS, JS statis
├── requirements.txt
└── .env.example
```

---

## ⚙️ Instalasi

### 1. Persyaratan Sistem

- **Python** 3.10 atau lebih baru
- **MetaTrader 5** terinstall di Windows
- **Visual Studio Code** (direkomendasikan)
- Akun broker MT5 (Demo atau Real)

> ⚠️ MetaTrader5 Python library hanya tersedia di **Windows**. Untuk sistem lain, bot akan berjalan dalam mode simulasi.

---

### 2. Clone / Download Project

```bash
# Buat folder project
mkdir ai_trading_bot
cd ai_trading_bot

# Letakkan semua file di folder ini
```

---

### 3. Buat Virtual Environment

```bash
# Buat virtual environment
python -m venv venv

# Aktifkan (Windows)
venv\Scripts\activate

# Aktifkan (Linux/Mac)
source venv/bin/activate
```

---

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

Jika ada error pada `MetaTrader5`:
```bash
pip install MetaTrader5
# Jika gagal di non-Windows, lewati saja - bot akan mode simulasi
```

---

### 5. Konfigurasi Environment

```bash
# Salin file contoh
copy .env.example .env    # Windows
cp .env.example .env      # Linux/Mac
```

Edit file `.env`:

```env
# MetaTrader 5 - ISI SESUAI AKUN ANDA
MT5_LOGIN=12345678
MT5_PASSWORD=password_anda
MT5_SERVER=BrokerAnda-Demo

# Risk Management
RISK_PER_TRADE=0.01       # 1% per trade
MIN_CONFIDENCE=80         # Entry hanya jika AI > 80%

# Dashboard
DASHBOARD_PORT=5000
```

---

### 6. Cara Koneksi MT5

1. Buka **MetaTrader 5** di komputer
2. Login ke akun broker (Demo/Real)
3. Aktifkan **Algo Trading** di MT5 (Tools → Options → Expert Advisors → Allow automated trading)
4. Isi `MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER` di file `.env`

---

## 🚀 Cara Menjalankan

### Menjalankan Bot Trading Saja

```bash
python main.py
```

atau

```bash
python main.py bot
```

---

### Menjalankan Dashboard Saja

```bash
python main.py dashboard
```

Buka browser: **http://localhost:5000**

---

### Menjalankan Bot + Dashboard Bersamaan

```bash
python main.py full
```

Bot trading berjalan + Dashboard tersedia di http://localhost:5000

---

### Menjalankan Backtesting

```bash
python main.py backtest
```

Atau via Dashboard → klik menu **Backtesting**

---

## 📊 Cara Kerja Bot

### Siklus Setiap 5 Menit:

```
1. Cek koneksi MT5
2. Update snapshot akun → Database
3. Monitor posisi aktif:
   - Cek Break Even (30% menuju TP)
   - Update Trailing Stop (50% menuju TP)
4. Scan semua pair:
   a. Ambil data M5, M15, H1
   b. Analisis SMC (BOS, ChoCH, Liquidity Grab)
   c. Analisis teknikal (EMA, RSI, MACD, ADX)
   d. Cek sideways market (ADX < 25 → skip)
   e. Konfirmasi multi-timeframe
   f. AI Filter (XGBoost) → Confidence Score
   g. Jika confidence > 80% → Eksekusi
5. Auto retrain AI (setiap 24 jam)
6. Kirim laporan harian (23:55)
```

---

## 📈 Strategi Trading

### Smart Money Concept (SMC):
- **BOS (Break of Structure)**: Deteksi breakout dari swing high/low
- **ChoCH (Change of Character)**: Deteksi perubahan arah trend
- **Liquidity Grab**: Deteksi stop hunt di level kritis
- **Order Block**: Identifikasi area institusional

### Filter Teknikal:
- **Trend**: EMA 9/21/50/200 alignment
- **Momentum**: RSI, MACD, Stochastic
- **Volatilitas**: ADX (minimal 25 untuk entry)
- **Volume**: Minimal 1.2x volume rata-rata
- **Market Sideways**: Otomatis skip jika ADX < 25

### AI Machine Learning:
- **Algoritma**: XGBoost Classifier
- **Fitur**: 20+ fitur dari indikator teknikal + SMC
- **Training**: Otomatis dari histori trade di database
- **Confidence**: 0-100%, entry hanya jika > 80%
- **Retrain**: Setiap 24 jam otomatis

---

## 🛡️ Risk Management

| Parameter | Nilai |
|-----------|-------|
| Risk per trade | 1% dari balance |
| Max posisi per pair | 1 |
| Max total posisi | 4 |
| Minimum Risk:Reward | 1:2 |
| Break Even | Aktif di 30% TP |
| Trailing Stop | Aktif di 50% TP |
| SL berbasis | 1.5x ATR |
| TP berbasis | 3.0x ATR |

**Adaptive Lot Sizing:**
- Winrate ≥ 65%: Risk normal (100%)
- Winrate 55-64%: Risk 80%
- Winrate 45-54%: Risk 60%
- Winrate 35-44%: Risk 40%
- Winrate < 35%: Risk 25%

---

## 🔧 Konfigurasi Lanjutan

Edit `config.py` untuk menyesuaikan:

```python
# Ubah threshold confidence minimum
MIN_CONFIDENCE = 80       # default: 80%

# Ubah risk per trade
RISK_PER_TRADE = 0.01    # default: 1%

# Ubah interval pengecekan
CHECK_INTERVAL_SECONDS = 300  # default: 5 menit

# Ubah parameter SMC
BOS_THRESHOLD = 0.0003    # threshold break of structure
ADX_MIN_TREND = 25        # min ADX untuk entry
```

---

## 🐛 Troubleshooting

**Bot tidak terkoneksi ke MT5:**
```
- Pastikan MetaTrader 5 sudah terbuka
- Cek MT5_LOGIN, MT5_PASSWORD, MT5_SERVER di .env
- Pastikan "Allow automated trading" aktif di MT5
- Jalankan sebagai Administrator di Windows
```

**Dashboard tidak terbuka:**
```
- Pastikan port 5000 tidak digunakan aplikasi lain
- Coba ganti DASHBOARD_PORT=5001 di .env
- Akses: http://127.0.0.1:5000
```

**Import Error xgboost:**
```bash
pip install xgboost
# Jika gagal, bot otomatis pakai GradientBoosting sebagai fallback
```

---

## ⚠️ Disclaimer

> **PERINGATAN**: Trading Forex mengandung risiko tinggi kehilangan modal. Sistem ini adalah alat bantu analisis, bukan jaminan profit. Hasil backtest tidak menjamin performa di masa depan. Gunakan dengan akun demo terlebih dahulu sebelum trading dengan uang nyata. Pengembang tidak bertanggung jawab atas kerugian trading.

---

## 📝 Log Files

Log tersimpan di `logs/trading_bot.log`:

```
2024-01-15 10:30:00 | INFO     | main | 🔄 Iterasi #1
2024-01-15 10:30:01 | INFO     | signal_generator | 🎯 Sinyal BUY terdeteksi!
2024-01-15 10:30:02 | INFO     | ai_model | 🤖 AI Score: 87.3% | Rekomendasi: STRONG_ENTRY
2024-01-15 10:30:03 | INFO     | mt5_connector | ✅ Order berhasil: #12345678 BUY XAUUSD
```

---

## 🔄 Update & Maintenance

```bash
# Backup database sebelum update
copy data\trading_bot.db data\trading_bot_backup.db

# Hapus model lama jika ingin retrain dari awal
del models\*.pkl

# Lihat log terbaru
tail -f logs/trading_bot.log    # Linux
Get-Content logs/trading_bot.log -Wait    # Windows PowerShell
```
