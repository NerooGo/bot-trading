"""
config.py - Konfigurasi Pusat AI Trading Bot
"""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # Lanjut tanpa dotenv, pakai nilai default

# ============================================================
# TRADING PAIRS
# ============================================================
TRADING_PAIRS = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY"]

# ============================================================
# TIMEFRAMES
# ============================================================
TIMEFRAME_ANALYSIS = {
    # Mode scalp aktif: entry cepat, konfirmasi tetap pakai timeframe lebih besar.
    "entry": "M1",
    "primary": "M5",
    "trend": "M15",
}

# ============================================================
# MT5 SETTINGS
# ============================================================
MT5_LOGIN = int(os.getenv("MT5_LOGIN", 0))
MT5_PASSWORD = os.getenv("MT5_PASSWORD", "")
MT5_SERVER = os.getenv("MT5_SERVER", "")

# ============================================================
# RISK MANAGEMENT
# ============================================================
RISK_PER_TRADE = float(os.getenv("RISK_PER_TRADE", 0.005))       # 0.5% untuk mode aktif
MAX_POSITIONS_PER_PAIR = int(os.getenv("MAX_POSITIONS_PER_PAIR", 2))
MAX_TOTAL_POSITIONS = int(os.getenv("MAX_TOTAL_POSITIONS", 8))
MIN_RISK_REWARD = float(os.getenv("MIN_RISK_REWARD", 1.5))
TRAILING_STOP_ACTIVATION = 0.5   # Aktifkan trailing stop setelah 50% TP
BREAKEVEN_ACTIVATION = 0.3       # Aktifkan break even setelah 30% TP

# ============================================================
# AI SETTINGS
# ============================================================
MIN_CONFIDENCE = float(os.getenv("MIN_CONFIDENCE", 50))
ENTRY_CONFIDENCE_THRESHOLD = float(os.getenv("ENTRY_CONFIDENCE_THRESHOLD", 50))
AI_SKIP_CONFIDENCE = float(os.getenv("AI_SKIP_CONFIDENCE", 45))
AI_PROBABILITY_FILTER_ENABLED = os.getenv("AI_PROBABILITY_FILTER_ENABLED", "false").lower() == "true"
STRICT_TREND_GUARD = os.getenv("STRICT_TREND_GUARD", "false").lower() == "true"
RETRAIN_INTERVAL_HOURS = int(os.getenv("RETRAIN_INTERVAL_HOURS", 24))
MIN_TRAINING_SAMPLES = int(os.getenv("MIN_TRAINING_SAMPLES", 100))

# ============================================================
# DATABASE
# ============================================================
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data/trading_bot.db")

# ============================================================
# DASHBOARD
# ============================================================
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "ai_trading_secret_2024")
DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", 5000))
DASHBOARD_HOST = os.getenv("DASHBOARD_HOST", "0.0.0.0")

# ============================================================
# LOGGING
# ============================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR = "logs"
LOG_FILE = "logs/trading_bot.log"

# ============================================================
# PATHS
# ============================================================
MODELS_DIR = "models"
DATA_DIR = "data"
SCREENSHOTS_DIR = "screenshots"

# ============================================================
# STRATEGY PARAMETERS
# ============================================================
# SMC Parameters
SMC_LOOKBACK = 50           # Candle lookback untuk struktur
BOS_THRESHOLD = 0.0003      # Threshold Break of Structure
CHOCH_THRESHOLD = 0.0002    # Threshold Change of Character
LIQUIDITY_GRAB_PIPS = 5     # Pips untuk liquidity grab

# Trend Parameters
EMA_FAST = 9
EMA_MEDIUM = 21
EMA_SLOW = 50
EMA_TREND = 200

# Momentum Parameters
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# Volume Parameters
VOLUME_MA_PERIOD = 20
MIN_VOLUME_RATIO = 1.2      # Volume minimal 1.2x dari rata-rata

# ATR Parameters
ATR_PERIOD = 14
ATR_MULTIPLIER_SL = 1.5    # SL = 1.5x ATR
ATR_MULTIPLIER_TP = 3.0    # TP = 3.0x ATR (RR 2:1)

# Sideways Detection
ADX_PERIOD = 14
ADX_MIN_TREND = 12          # Mode scalp: cukup ada directional bias

# ============================================================
# BOT SETTINGS
# ============================================================
CHECK_INTERVAL_SECONDS = 60     # Mode scalp: cek setiap 1 menit
ALLOW_ASIAN_SESSION = os.getenv("ALLOW_ASIAN_SESSION", "true").lower() == "true"
ATR_MIN_RATIO = float(os.getenv("ATR_MIN_RATIO", 0.70))
MIN_CANDLE_RANGE_ATR_RATIO = float(os.getenv("MIN_CANDLE_RANGE_ATR_RATIO", 0.0))
MIN_BODY_RATIO = float(os.getenv("MIN_BODY_RATIO", 0.0))
MAX_SPREAD_PIPS = {
    "XAUUSD": 50,
    "EURUSD": 20,
    "GBPUSD": 25,
    "USDJPY": 20
}

# Pip values (untuk kalkulasi lot)
PIP_VALUE = {
    "XAUUSD": 0.01,
    "EURUSD": 0.0001,
    "GBPUSD": 0.0001,
    "USDJPY": 0.01
}

# Digits
SYMBOL_DIGITS = {
    "XAUUSD": 2,
    "EURUSD": 5,
    "GBPUSD": 5,
    "USDJPY": 3
}
