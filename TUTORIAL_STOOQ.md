# 📥 Tutorial: Download Data Stooq untuk Backtesting

Tutorial ini menjelaskan cara menggunakan **Stooq.com** sebagai sumber data historis Forex untuk backtest di proyek `ai_trading_bot_optimized`.

---

## Apa itu Stooq?

**Stooq.com** adalah sumber data finansial gratis yang mendukung download CSV langsung tanpa login. Format datanya sudah bersih (`Date,Open,High,Low,Close,Volume`) dan siap pakai.

---

## Simbol Stooq untuk Forex

| Pair | Simbol Stooq |
|------|-------------|
| Gold / XAUUSD | `xauusd` |
| EUR/USD | `eurusd` |
| GBP/USD | `gbpusd` |
| USD/JPY | `usdjpy` |

---

## Cara 1: Download Manual via Browser

Tempel URL berikut di browser, tekan Enter → file CSV otomatis terunduh:

```
# EURUSD – 3 tahun (2022-2024)
https://stooq.com/q/d/l/?s=eurusd&d1=20220101&d2=20241231&i=d

# XAUUSD – 3 tahun
https://stooq.com/q/d/l/?s=xauusd&d1=20220101&d2=20241231&i=d

# GBPUSD – 3 tahun
https://stooq.com/q/d/l/?s=gbpusd&d1=20220101&d2=20241231&i=d

# USDJPY – 3 tahun
https://stooq.com/q/d/l/?s=usdjpy&d1=20220101&d2=20241231&i=d
```

### Parameter URL

| Parameter | Keterangan | Contoh |
|-----------|-----------|--------|
| `s` | Simbol | `eurusd` |
| `d1` | Tanggal mulai (YYYYMMDD) | `20220101` |
| `d2` | Tanggal akhir (YYYYMMDD) | `20241231` |
| `i` | Interval: `d`=daily, `w`=weekly, `m`=monthly | `d` |

Simpan file CSV yang terunduh ke folder: `data/stooq/`

---

## Cara 2: Download Otomatis via Script Python

Proyek ini sudah dilengkapi script `stooq_downloader.py`.

### Instalasi dependency

```bash
pip install requests pandas
```

### Download semua pair (3 tahun terakhir)

```bash
python stooq_downloader.py
```

### Download pair tertentu

```bash
python stooq_downloader.py --symbol eurusd
```

### Tentukan rentang tanggal sendiri

```bash
python stooq_downloader.py --symbol xauusd --start 20200101 --end 20241231
```

### Download semua pair dengan interval mingguan

```bash
python stooq_downloader.py --interval w
```

### Lihat semua opsi

```bash
python stooq_downloader.py --help
```

Hasil download tersimpan di: `data/stooq/EURUSD_daily.csv`, `data/stooq/XAUUSD_daily.csv`, dst.

---

## Format CSV yang Dihasilkan

```
Date,Open,High,Low,Close,Volume
2022-01-03,1.13029,1.13397,1.12874,1.13010,0
2022-01-04,1.13010,1.13368,1.12757,1.12889,0
2022-01-05,1.12889,1.13005,1.12427,1.12596,0
...
```

> Volume Forex di Stooq biasanya `0` — ini normal, bot menggunakan tick volume dari MT5.

---

## Cara Menggunakan Data Stooq di Backtester

### Langkah 1 – Download data

```bash
python stooq_downloader.py
# Hasil: data/stooq/EURUSD_daily.csv, dst.
```

### Langkah 2 – Jalankan backtesting

```bash
python main.py backtest
```

### Langkah 3 – Atau jalankan run_backtest.py langsung

```bash
python run_backtest.py
```

---

## Integrasi dengan backtester.py

Buka `backtester.py`, cari bagian pengambilan data historis. Ganti atau tambahkan fungsi berikut:

```python
import pandas as pd
import os

def load_stooq_data(symbol: str, data_dir: str = "data/stooq") -> pd.DataFrame:
    """
    Muat data historis dari file CSV Stooq.
    
    Parameters
    ----------
    symbol   : nama pair, misal 'EURUSD'
    data_dir : folder tempat file CSV tersimpan
    
    Returns
    -------
    DataFrame dengan kolom Date, Open, High, Low, Close, Volume
    """
    filepath = os.path.join(data_dir, f"{symbol.upper()}_daily.csv")
    
    if not os.path.exists(filepath):
        raise FileNotFoundError(
            f"File tidak ditemukan: {filepath}\n"
            f"Jalankan dulu: python stooq_downloader.py --symbol {symbol.lower()}"
        )
    
    df = pd.read_csv(filepath, parse_dates=["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    df.set_index("Date", inplace=True)
    return df


# Contoh penggunaan di backtester:
def get_historical_data(symbol, timeframe="D1", count=1000):
    """
    Ambil data historis - pakai Stooq jika MT5 tidak tersedia.
    """
    try:
        # Coba dari MT5 dulu
        import MetaTrader5 as mt5
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is not None:
            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"], unit="s")
            df.set_index("time", inplace=True)
            return df
    except ImportError:
        pass
    
    # Fallback ke data Stooq
    print(f"[INFO] MT5 tidak tersedia, menggunakan data Stooq untuk {symbol}")
    df = load_stooq_data(symbol)
    # Rename kolom agar sesuai format MT5
    df.columns = [c.lower() for c in df.columns]
    df.rename(columns={"open": "open", "high": "high", "low": "low",
                        "close": "close", "volume": "tick_volume"}, inplace=True)
    return df.tail(count)
```

---

## Perbandingan Sumber Data

| Fitur | Yahoo Finance | Stooq | MT5 Live |
|-------|--------------|-------|---------|
| Gratis | ✅ | ✅ | ✅ (akun broker) |
| Tanpa login | ✅ | ✅ | ❌ |
| Data Forex | ✅ | ✅ | ✅ |
| XAUUSD | ⚠️ (GC=F, berbeda) | ✅ | ✅ |
| Intraday (M5, M15) | ❌ | ❌ | ✅ |
| Download URL langsung | ❌ | ✅ | ❌ |
| Format bersih | ⚠️ (perlu parsing) | ✅ | ✅ |

> **Stooq direkomendasikan** untuk backtesting harian karena simbol sama persis dengan yang dipakai bot (XAUUSD, EURUSD, dll) dan bisa didownload tanpa library tambahan.

---

## Troubleshooting

**File CSV kosong / hanya header:**
- Pastikan tanggal tidak lebih dari hari ini
- Stooq mungkin membatasi request berulang → tunggu 1-2 menit lalu coba lagi

**Simbol tidak ditemukan:**
- Cek halaman stooq.com secara manual: `https://stooq.com/q/?s=eurusd`
- Pastikan simbol lowercase

**Error SSL/Timeout:**
```bash
pip install --upgrade certifi requests
```

**Data XAUUSD volume selalu 0:**
- Normal untuk Forex di Stooq. Bot menggunakan ATR untuk ukuran lot, bukan volume.

---

## Catatan Penting

> ⚠️ Data Stooq hanya tersedia timeframe **Daily ke atas** (daily, weekly, monthly).
> Untuk backtest di timeframe M5/M15/H1, gunakan data dari MT5 langsung.
> Data Stooq cocok untuk validasi strategi dan melihat gambaran besar performa bot.

---

*Tutorial ini bagian dari proyek ai_trading_bot_optimized*
