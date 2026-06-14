"""
config_optimized.py - Patch konfigurasi untuk strategi yang dioptimasi
Import ini menggantikan nilai dari config.py yang perlu diubah.
Gunakan: from config_optimized import *
"""

# ──────────────────────────────────────────────
#  Override nilai dari config.py
# ──────────────────────────────────────────────

# Confidence minimum diangkat ke 75 (dari 80 lama yang tidak tepat sasaran)
MIN_CONFIDENCE = 75

# TP = 2× SL (Risk Reward 1:2)
ATR_MULTIPLIER_SL = 1.5    # SL = 1.5× ATR
ATR_MULTIPLIER_TP = 3.0    # biarkan, TP nanti dihitung manual 2×SL di signal_generator_v2

MIN_RISK_REWARD = 2.0       # Minimum RR 1:2

# Break Even & Trailing Stop
BREAKEVEN_ACTIVATION   = 1.0   # Aktif setelah 1R profit
TRAILING_STOP_ACTIVATION = 1.5  # Aktif setelah 1.5R profit
TRAILING_STOP_DISTANCE = 0.5   # Jarak trailing 0.5R

# ADX minimum diperkuat
ADX_MIN_TREND = 25

# BOS threshold sedikit diperketat (default 0.0003)
BOS_THRESHOLD  = 0.0004
CHOCH_THRESHOLD = 0.0003

# Scan interval – tetap 5 menit
CHECK_INTERVAL_SECONDS = 300

# H1 EMA untuk trend filter
H1_EMA_TREND_FAST = 50
H1_EMA_TREND_SLOW = 200

# Session UTC bounds (jam:menit)
SESSION_LONDON_START   = (7, 0)
SESSION_LONDON_END     = (16, 0)
SESSION_NY_START       = (12, 0)
SESSION_NY_END         = (21, 0)

# News filter block window (menit)
NEWS_BLOCK_BEFORE = 30
NEWS_BLOCK_AFTER  = 30

# Volatility: ATR harus >= rasio ini × ATR rata-rata 20 candle
ATR_MIN_RATIO = 0.85

# Volume: minimal 1.2× rata-rata
MIN_VOLUME_RATIO = 1.2

# AI filter: minimal probabilitas
AI_MIN_PROBABILITY = 0.70

# Max trade per hari (quality over quantity)
MAX_TRADES_PER_DAY = 15

# Spread maximum (pips) – sudah di config.py tapi diperjelas
MAX_SPREAD_PIPS = {
    "XAUUSD": 40,   # lebih ketat dari 50
    "EURUSD": 15,
    "GBPUSD": 20,
    "USDJPY": 15,
}
