# 🤖 AI Trading Bot — Optimization Guide
**Target: Winrate 50–60% | Profit Factor > 1.5 | 5–15 setup/hari**

---

## 📁 File Baru yang Ditambahkan

| File | Fungsi |
|------|--------|
| `filters.py` | Session, News, Volatility, Entry Quality filter |
| `confidence_scorer.py` | Sistem penilaian 0–100, min entry = 75 |
| `trade_management.py` | BE @ 1R, Trailing @ 1.5R, TP = 2×SL |
| `signal_generator_v2.py` | Signal generator lengkap semua filter |
| `config_optimized.py` | Override nilai config untuk strategi baru |

---

## 🔧 Cara Integrasi ke main.py

Ganti baris ini di `main.py` — method `_analyze_and_trade`:

```python
# SEBELUM (lama):
from signal_generator import signal_generator
signal = self.signal_gen.generate_signal(pair, df_m5, df_m15, df_h1)

# SESUDAH (baru):
from signal_generator_v2 import enhanced_signal_generator

# Ambil AI probability dari model (jika ada)
ai_prob = 0.0
try:
    ai_prob = self.ai.predict_probability(signal_temp, df_m15, df_h1)
except Exception:
    ai_prob = 0.0

signal = enhanced_signal_generator.generate_signal_v2(
    pair=pair,
    df_m5=df_m5,
    df_m15=df_m15,
    df_h1=df_h1,
    current_spread=self.mt5.get_current_spread(pair),
    ai_probability=ai_prob,
)

# Log lengkap alasan entry
if signal.signal_type != "NONE":
    logger.info(signal.get_full_entry_reason())
```

---

## 📊 10 Optimasi yang Diterapkan

### 1. Multi Timeframe Filter (MTF)
**File:** `signal_generator_v2.py` → `_get_h1_ema_filter()`

```
H1: Trend utama (EMA50 vs EMA200)
M15: Entry setup
M5:  Trigger/konfirmasi

BUY  → hanya jika EMA50 > EMA200 di H1
SELL → hanya jika EMA50 < EMA200 di H1
```

### 2. Session Filter
**File:** `filters.py` → `SessionFilter`

```
✅ London:          07:00–16:00 UTC
✅ New York:        12:00–21:00 UTC
✅ Overlap:         12:00–16:00 UTC  ← setup terbaik
❌ Asian:           00:00–07:00 UTC  → diblokir
❌ Rollover:        21:50–22:10 UTC  → diblokir
```

### 3. Volatility Filter (ATR)
**File:** `filters.py` → `VolatilityFilter`

```python
if ATR_current < ATR_avg_20 * 0.85:
    → Skip entry  # Market sepi/choppy
```

### 4. Confidence Scoring (min 75/100)
**File:** `confidence_scorer.py`

```
+20  H1 Trend Aligned (EMA50/200)
+20  Break of Structure (BOS)
+15  Retest Valid (OB/S-R)
+15  Momentum Kuat (RSI + MACD)
+15  Volume > Rata-rata (×1.2)
+15  Tidak ada S/R menghalangi (>1.5 ATR)
─────────────────────────────
Max: 100  |  Entry threshold: 75
```

### 5. News Filter
**File:** `filters.py` → `NewsFilter`

```python
# Set waktu berita merah (UTC) di config/database:
news_filter.set_news_events([
    "2025-06-02 12:30",  # NFP
    "2025-06-04 14:00",  # FOMC
])
# Blok: 30 menit sebelum & 30 menit sesudah
```

### 6. Trade Management
**File:** `trade_management.py`

```
TP  = Entry ± 2 × Risk_Distance
BE  aktif @ 1R profit  → SL geser ke Entry
TS  aktif @ 1.5R profit → Trailing 0.5R di belakang harga
```

### 7. Entry Quality Filter
**File:** `filters.py` → `EntryQualityFilter`

```
❌ ADX < 25          → Sideways, skip
❌ Spread > limit    → Spread tinggi, skip
❌ Candle range < 30% ATR → Candle terlalu kecil
❌ Body ratio < 25%  → Candle doji/spinning top
```

### 8. Machine Learning Filter (XGBoost/RandomForest)
**File:** `ai_model.py` (sudah ada, tambah method `predict_probability`)

```python
# Features yang digunakan:
["RSI", "ATR", "EMA50", "EMA200", "ADX",
 "Volume", "BOS", "CHOCH", "trend_score",
 "momentum_score", "smc_score"]

# Entry hanya jika probabilitas >= 70%
if ai_probability < 0.70:
    → Skip entry
```

### 9. Frekuensi Entry (Kualitas > Kuantitas)
```
- Scan setiap 5 menit (CHECK_INTERVAL = 300 detik)
- Target: 5–15 setup berkualitas per hari
- Max 15 trade/hari (MAX_TRADES_PER_DAY = 15)
- Bot tidak memaksa entry jika tidak ada setup valid
```

### 10. Output Entry Reason (Transparency)
**Contoh output saat entry:**
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━
📌 GBPUSD | BUY | TF: M15
💰 Entry: 1.27450 | SL: 1.27300 | TP: 1.27750
📐 Risk/Reward: 1:2.0
━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔍 ALASAN ENTRY:
  📊 Trend H1   : ✅ Aligned  (EMA50>EMA200)
  💥 BOS        : ✅  ChoCH: ❌
  📈 ATR        : Volatilitas OK (ATR=0.00180)
  📉 ADX        : 31.4 (Trending ✅)
  🎯 Confidence : 85/100 (✅)
  🤖 AI Prob    : 78.2% (✅)
  ⏰ Session    : Sesi aktif: London-NY Overlap
━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 Breakdown Skor:
  ✅ H1 Trend Aligned: +20
  ✅ Break of Structure: +20
  ➖ Retest Valid: +0
  ✅ Momentum Kuat: +15
  ✅ Volume > Avg: +15
  ✅ No S/R Blocking: +15
━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## 📈 Proyeksi Peningkatan Performa

| Metrik | Sebelum | Target | Catatan |
|--------|---------|--------|---------|
| Winrate | 36% | 50–60% | +Session +MTF +Confidence |
| Profit Factor | 1.14 | >1.5 | +RR 2:1 +BE +TS |
| Max Drawdown | 1.13% | <2% | +Quality filter |
| Trade/hari | ~3–4 | 5–15 | Scan tetap 5 menit |
| Avg RR | ~1.3 | 2.0 | TP = 2×SL fixed |

---

## ⚙️ Tips Untuk Laptop Tidak 24 Jam

```python
# Di config_optimized.py atau .env:
# Atur jam kerja bot sesuai waktu Anda bisa menyala laptop

# Contoh: Laptop menyala 09:00-23:00 WIB (02:00-16:00 UTC)
# → Otomatis dapat London Session + sebagian NY Session

```

---

## 🚀 Langkah Deploy

```bash
# 1. Install dependency baru (jika belum)
pip install pytz xgboost scikit-learn

# 2. Jalankan bot dengan optimizer
python main.py bot

# 3. Atau dengan dashboard
python main.py full
```

---

*Generated by AI Trading Bot Optimizer — v2.0*
