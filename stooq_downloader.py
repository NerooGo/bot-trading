"""
stooq_downloader.py
====================
Script download data historis Forex dari Stooq.com
untuk keperluan backtesting ai_trading_bot.

Cara pakai:
  python stooq_downloader.py
  python stooq_downloader.py --symbol eurusd --start 20220101 --end 20241231
"""

import os
import argparse
import requests
import pandas as pd
from datetime import datetime, timedelta

# ──────────────────────────────────────────────
# Mapping simbol Stooq
# ──────────────────────────────────────────────
SYMBOL_MAP = {
    "XAUUSD": "xauusd",
    "EURUSD": "eurusd",
    "GBPUSD": "gbpusd",
    "USDJPY": "usdjpy",
}

INTERVAL_MAP = {
    "d": "Daily (1 hari)",
    "w": "Weekly (1 minggu)",
    "m": "Monthly (1 bulan)",
}


def download_stooq(symbol: str, d1: str, d2: str, interval: str = "d") -> pd.DataFrame:
    """
    Download data OHLCV dari Stooq.com.

    Parameters
    ----------
    symbol   : simbol stooq, misal 'eurusd'
    d1       : tanggal mulai format YYYYMMDD, misal '20220101'
    d2       : tanggal akhir format YYYYMMDD, misal '20241231'
    interval : 'd' = daily, 'w' = weekly, 'm' = monthly

    Returns
    -------
    DataFrame dengan kolom: Date, Open, High, Low, Close, Volume
    """
    url = (
        f"https://stooq.com/q/d/l/"
        f"?s={symbol}&d1={d1}&d2={d2}&i={interval}"
    )
    print(f"  ⏬  Mengunduh: {url}")

    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"  ❌  Gagal download: {e}")
        return pd.DataFrame()

    # Stooq kadang mengembalikan HTML error jika simbol salah
    if "<html" in resp.text[:200].lower():
        print("  ❌  Respons bukan CSV — cek simbol/tanggal.")
        return pd.DataFrame()

    from io import StringIO
    df = pd.read_csv(StringIO(resp.text))

    if df.empty or "Date" not in df.columns:
        print("  ❌  Data kosong atau format tidak dikenali.")
        return pd.DataFrame()

    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    return df


def save_csv(df: pd.DataFrame, symbol: str, output_dir: str = "data/stooq") -> str:
    """Simpan DataFrame ke CSV di folder output_dir."""
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"{symbol.upper()}_daily.csv")
    df.to_csv(filename, index=False)
    return filename


def main():
    parser = argparse.ArgumentParser(
        description="Download data Forex dari Stooq untuk backtesting"
    )
    parser.add_argument(
        "--symbol",
        default=None,
        help="Simbol tunggal (misal: eurusd). Default: download semua.",
    )
    parser.add_argument(
        "--start",
        default=None,
        help="Tanggal mulai YYYYMMDD. Default: 3 tahun lalu.",
    )
    parser.add_argument(
        "--end",
        default=None,
        help="Tanggal akhir YYYYMMDD. Default: hari ini.",
    )
    parser.add_argument(
        "--interval",
        default="d",
        choices=["d", "w", "m"],
        help="Interval: d=daily, w=weekly, m=monthly. Default: d.",
    )
    parser.add_argument(
        "--output",
        default="data/stooq",
        help="Folder output. Default: data/stooq",
    )
    args = parser.parse_args()

    # Tanggal default
    today = datetime.today()
    three_years_ago = today - timedelta(days=3 * 365)
    d1 = args.start or three_years_ago.strftime("%Y%m%d")
    d2 = args.end   or today.strftime("%Y%m%d")

    # Simbol yang akan diunduh
    if args.symbol:
        symbols = {args.symbol.upper(): args.symbol.lower()}
    else:
        symbols = SYMBOL_MAP

    print("=" * 55)
    print("  📥  Stooq Forex Downloader")
    print(f"  📅  Periode  : {d1} → {d2}")
    print(f"  ⏱️   Interval : {INTERVAL_MAP.get(args.interval, args.interval)}")
    print(f"  📂  Output   : {args.output}/")
    print("=" * 55)

    results = []
    for display_sym, stooq_sym in symbols.items():
        print(f"\n[{display_sym}]")
        df = download_stooq(stooq_sym, d1, d2, args.interval)
        if df.empty:
            print(f"  ⚠️   Data {display_sym} tidak tersedia, dilewati.")
            continue

        filepath = save_csv(df, display_sym, args.output)
        print(f"  ✅  {len(df)} baris tersimpan → {filepath}")
        print(f"      Rentang: {df['Date'].min().date()} s/d {df['Date'].max().date()}")
        results.append((display_sym, filepath, len(df)))

    print("\n" + "=" * 55)
    print(f"  ✔️   Selesai! {len(results)} file berhasil diunduh.")
    for sym, path, rows in results:
        print(f"      {sym:8s} → {path}  ({rows} baris)")
    print("=" * 55)
    print()
    print("💡 Cara pakai di backtester:")
    print("   Edit backtester.py → ganti sumber data ke folder data/stooq/")
    print("   Atau lihat TUTORIAL_STOOQ.md untuk panduan lengkap.")


if __name__ == "__main__":
    main()
