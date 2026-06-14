"""
run_backtest_mt5.py
====================
Backtest menggunakan data historis NYATA dari MetaTrader 5.

Cara jalankan:
  python run_backtest_mt5.py
  python run_backtest_mt5.py --pair EURUSD --years 3 --tf M15
  python run_backtest_mt5.py --pair ALL --years 2 --tf H1
"""

import sys
import os
import argparse
import logging
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# ── Setup logging ────────────────────────────────────────────────────
os.makedirs("data", exist_ok=True)
os.makedirs("models", exist_ok=True)
os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/backtest_mt5.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# ── Import MT5 ───────────────────────────────────────────────────────
try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

from backtester import Backtester
from config import TRADING_PAIRS

# ── Mapping timeframe ────────────────────────────────────────────────
TF_MAP = {
    "M1":  1,    "M5":  5,   "M15": 15,  "M30": 30,
    "H1":  60,   "H4":  240, "D1":  1440,
}

TF_MT5 = {
    "M1":  mt5.TIMEFRAME_M1  if MT5_AVAILABLE else 1,
    "M5":  mt5.TIMEFRAME_M5  if MT5_AVAILABLE else 5,
    "M15": mt5.TIMEFRAME_M15 if MT5_AVAILABLE else 15,
    "M30": mt5.TIMEFRAME_M30 if MT5_AVAILABLE else 30,
    "H1":  mt5.TIMEFRAME_H1  if MT5_AVAILABLE else 60,
    "H4":  mt5.TIMEFRAME_H4  if MT5_AVAILABLE else 240,
    "D1":  mt5.TIMEFRAME_D1  if MT5_AVAILABLE else 1440,
} if MT5_AVAILABLE else {}

MAX_MT5_BARS_PER_REQUEST = 99_999


def estimate_bar_count(timeframe_str: str, years: int) -> int:
    """Estimate candles needed for the requested lookback, capped by MT5."""
    minutes = TF_MAP.get(timeframe_str)
    if not minutes:
        return 10_000

    # Add a small buffer because markets close on weekends and broker history
    # limits can make exact date-range requests fail on some terminals.
    days = years * 365 + 45
    estimated = int((days * 24 * 60) / minutes)
    return min(MAX_MT5_BARS_PER_REQUEST, max(500, estimated))


def resolve_mt5_symbol(symbol: str) -> str:
    """Find the broker's actual symbol name, including common suffix variants."""
    if mt5.symbol_select(symbol, True):
        return symbol

    candidates = list(mt5.symbols_get(f"*{symbol}*") or [])
    candidates.extend(mt5.symbols_get(f"{symbol}*") or [])

    seen = set()
    unique_candidates = []
    for candidate in candidates:
        if candidate.name not in seen:
            seen.add(candidate.name)
            unique_candidates.append(candidate)

    for candidate in unique_candidates:
        if mt5.symbol_select(candidate.name, True):
            logger.info(f"  Simbol broker terdeteksi: {symbol} -> {candidate.name}")
            return candidate.name

    examples = ", ".join(candidate.name for candidate in unique_candidates[:8])
    hint = f" Kandidat ditemukan: {examples}" if examples else ""
    raise RuntimeError(
        f"Simbol '{symbol}' tidak tersedia di broker ini.\n"
        f"Cek nama simbol di Market Watch MT5 (misal: XAUUSD, EURUSDm, dll).{hint}"
    )


def rates_to_dataframe(rates) -> pd.DataFrame:
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df.set_index("time", inplace=True)
    df = df.rename(columns={
        "open":        "Open",
        "high":        "High",
        "low":         "Low",
        "close":       "Close",
        "tick_volume": "Volume",
    })
    df = df[["Open", "High", "Low", "Close", "Volume"]]
    return df.sort_index()


# ════════════════════════════════════════════════════════════════════
def connect_mt5() -> bool:
    """Buat koneksi ke MT5 menggunakan kredensial dari .env"""
    if not MT5_AVAILABLE:
        logger.error("❌  Library MetaTrader5 tidak terinstall.")
        logger.error("    Jalankan: pip install MetaTrader5")
        return False

    from config import MT5_LOGIN, MT5_PASSWORD, MT5_SERVER

    logger.info(f"🔌  Menghubungkan ke MT5...")
    logger.info(f"    Login  : {MT5_LOGIN}")
    logger.info(f"    Server : {MT5_SERVER}")

    # Initialize dulu tanpa login
    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe"):
        logger.error(f"❌  mt5.initialize() gagal: {mt5.last_error()}")
        logger.error("    Pastikan MetaTrader 5 sudah terinstall di PC ini.")
        return False

    # Login dengan kredensial dari .env
    if MT5_LOGIN and MT5_PASSWORD and MT5_SERVER:
        ok = mt5.login(
            login=int(MT5_LOGIN),
            password=str(MT5_PASSWORD),
            server=str(MT5_SERVER)
        )
        if not ok:
            err = mt5.last_error()
            logger.error(f"❌  Login MT5 gagal: {err}")
            logger.error("    Cek MT5_LOGIN, MT5_PASSWORD, MT5_SERVER di file .env")
            logger.error("    Pastikan nama server PERSIS sama seperti di MT5")
            mt5.shutdown()
            return False
    else:
        logger.warning("⚠️  Kredensial .env kosong — mencoba pakai sesi MT5 yang aktif")

    info = mt5.account_info()
    if info is None:
        logger.error("❌  Gagal membaca info akun MT5.")
        mt5.shutdown()
        return False

    logger.info(f"✅  Terhubung ke MT5")
    logger.info(f"    Broker  : {info.company}")
    logger.info(f"    Server  : {info.server}")
    logger.info(f"    Login   : {info.login}")
    logger.info(f"    Balance : {info.balance:.2f} {info.currency}")
    return True


def disconnect_mt5():
    if MT5_AVAILABLE:
        mt5.shutdown()
        logger.info("🔌  Koneksi MT5 ditutup.")


# ════════════════════════════════════════════════════════════════════
def download_mt5_data(
    symbol: str,
    timeframe_str: str = "M15",
    years: int = 3,
) -> pd.DataFrame:
    """
    Ambil data historis OHLCV dari MT5.

    Returns DataFrame dengan index datetime dan kolom:
    Open, High, Low, Close, Volume
    """
    tf_mt5 = TF_MT5.get(timeframe_str)
    if tf_mt5 is None:
        raise ValueError(f"Timeframe '{timeframe_str}' tidak dikenal. Pilih: {list(TF_MAP.keys())}")

    date_from = datetime.now() - timedelta(days=years * 365 + 30)
    date_to = datetime.now()

    mt5_symbol = resolve_mt5_symbol(symbol)
    logger.info(f"  ⏬  Download {mt5_symbol} {timeframe_str} | {date_from.date()} → {date_to.date()}")

    rates = mt5.copy_rates_range(mt5_symbol, tf_mt5, date_from, date_to)
    range_error = mt5.last_error()
    fallback_error = None

    if rates is None or len(rates) == 0:
        count = estimate_bar_count(timeframe_str, years)
        logger.warning(
            f"  Range history kosong/ditolak untuk {mt5_symbol}: {range_error}. "
            f"Mencoba fallback {count:,} candle terbaru..."
        )
        rates = mt5.copy_rates_from_pos(mt5_symbol, tf_mt5, 0, count)
        fallback_error = mt5.last_error()

    if rates is None or len(rates) == 0:
        raise RuntimeError(
            f"MT5 tidak mengembalikan data untuk {mt5_symbol} {timeframe_str}.\n"
            f"Last error range: {range_error}\n"
            f"Last error fallback: {fallback_error}\n"
            f"Kemungkinan penyebab:\n"
            f"  1. Simbol belum ada di Market Watch\n"
            f"  2. Broker tidak menyediakan data sejauh {years} tahun\n"
            f"  3. Max. bars in chart MT5 terlalu kecil\n"
            f"  4. MT5 belum selesai sinkronisasi data (tunggu sebentar)"
        )

    df = rates_to_dataframe(rates)
    df = df[df.index >= pd.Timestamp(date_from)]

    if df.empty:
        raise RuntimeError(
            f"Data {mt5_symbol} berhasil diambil, tetapi tidak ada candle dalam periode "
            f"{date_from.date()} sampai {date_to.date()}."
        )

    logger.info(f"  ✅  {len(df):,} candles | {df.index[0].date()} – {df.index[-1].date()}")
    return df


# ════════════════════════════════════════════════════════════════════
def run_all(pairs: list, timeframe_str: str, years: int, balance: float):
    print("\n" + "=" * 70)
    print("  🔬  AI TRADING BOT — BACKTEST DENGAN DATA MT5 NYATA")
    print("=" * 70)
    print(f"  Pair      : {' | '.join(pairs)}")
    print(f"  Timeframe : {timeframe_str}")
    print(f"  Periode   : {years} tahun")
    print(f"  Modal     : ${balance:,.0f}")
    print("=" * 70)

    # Koneksi MT5
    if not connect_mt5():
        sys.exit(1)

    bt = Backtester()
    all_results = {}

    try:
        for pair in pairs:
            print(f"\n📊  [{pair}] Mengambil data dari MT5...")
            try:
                df = download_mt5_data(pair, timeframe_str, years)
            except RuntimeError as e:
                logger.error(f"❌  {e}")
                all_results[pair] = {"error": str(e)}
                continue

            print(f"   Menjalankan backtest {len(df):,} candles...")
            result = bt.run_backtest(pair, df, initial_balance=balance)
            result.print_summary()
            all_results[pair] = result.to_dict()

            # Simpan trade list ke CSV
            if result.trades_list:
                trades_df = pd.DataFrame(result.trades_list)
                csv_path = f"data/backtest_mt5_{pair}_{timeframe_str}.csv"
                trades_df.to_csv(csv_path, index=False)
                print(f"   💾  Trade list tersimpan → {csv_path}")

    finally:
        disconnect_mt5()

    # ── Ringkasan semua pair ─────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  📈  RINGKASAN SEMUA PAIR")
    print("=" * 70)
    print(f"  {'Pair':<12} {'WR%':>8} {'Trades':>8} {'PF':>6} {'DD%':>7} {'Sharpe':>7} {'Return$':>10}")
    print("  " + "-" * 66)

    total_profit = 0
    for pair, r in all_results.items():
        if "error" in r:
            print(f"  {pair:<12} ❌  ERROR: {r['error'][:40]}")
            continue
        total_profit += r.get("total_return", 0)
        icon = "✅" if r["winrate"] >= 60 else "🟡" if r["winrate"] >= 50 else "❌"
        print(
            f"  {pair:<12} "
            f"{r['winrate']:>7.1f}% "
            f"{r['total_trades']:>8} "
            f"{r['profit_factor']:>6.2f} "
            f"{r['max_drawdown']:>6.1f}% "
            f"{r['sharpe_ratio']:>7.2f} "
            f"${r['total_return']:>9,.0f}  {icon}"
        )

    print("  " + "-" * 66)
    print(f"\n  Total Return (semua pair): ${total_profit:,.2f}")
    print("=" * 70)
    print("\n⚠️   Hasil backtest bersifat indikatif.")
    print("    Performa aktual bergantung pada spread, slippage, dan kondisi pasar.\n")


# ════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Backtest AI Trading Bot menggunakan data historis MT5"
    )
    parser.add_argument(
        "--pair",
        default="ALL",
        help="Simbol pair: EURUSD / XAUUSD / GBPUSD / USDJPY / ALL. Default: ALL",
    )
    parser.add_argument(
        "--tf",
        default="M15",
        choices=list(TF_MAP.keys()),
        help="Timeframe. Default: M15",
    )
    parser.add_argument(
        "--years",
        type=int,
        default=3,
        help="Jumlah tahun data historis. Default: 3",
    )
    parser.add_argument(
        "--balance",
        type=float,
        default=10000.0,
        help="Modal awal simulasi (USD). Default: 10000",
    )
    args = parser.parse_args()

    if args.pair.upper() == "ALL":
        pairs = TRADING_PAIRS
    else:
        pairs = [args.pair.upper()]

    run_all(pairs, args.tf, args.years, args.balance)
