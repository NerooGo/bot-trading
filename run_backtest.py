"""
run_backtest.py - Script Backtesting Standalone
Jalankan: python run_backtest.py
"""
import sys
import os
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S',
    handlers=[logging.StreamHandler(sys.stdout)]
)

os.makedirs("data", exist_ok=True)
os.makedirs("models", exist_ok=True)
os.makedirs("logs", exist_ok=True)

from backtester import Backtester, generate_sample_data
from config import TRADING_PAIRS

print("\n" + "=" * 70)
print("  🔬 AI TRADING BOT - BACKTESTING MODULE")
print("=" * 70)
print(f"  Pair  : {' | '.join(TRADING_PAIRS)}")
print(f"  Periode: 3 Tahun")
print(f"  Modal  : $10,000")
print("=" * 70 + "\n")

bt = Backtester()
all_results = {}

for pair in TRADING_PAIRS:
    print(f"\n📊 Menjalankan backtest {pair}...")
    df = generate_sample_data(pair, years=3, timeframe_minutes=15)
    print(f"   Data: {len(df):,} candles ({df.index[0].date()} - {df.index[-1].date()})")
    
    result = bt.run_backtest(pair, df, initial_balance=10000.0)
    result.print_summary()
    all_results[pair] = result.to_dict()

# Summary keseluruhan
print("\n" + "=" * 70)
print("  📈 RINGKASAN SEMUA PAIR")
print("=" * 70)
print(f"  {'Pair':<12} {'WR%':>8} {'Trades':>8} {'PF':>8} {'DD%':>8} {'Sharpe':>8} {'Return$':>10}")
print("  " + "-" * 68)

total_profit = 0
for pair, r in all_results.items():
    if 'error' not in r:
        total_profit += r.get('total_return', 0)
        wr_color = "✅" if r['winrate'] >= 60 else "🟡" if r['winrate'] >= 50 else "❌"
        print(
            f"  {pair:<12} "
            f"{r['winrate']:>7.1f}% "
            f"{r['total_trades']:>8} "
            f"{r['profit_factor']:>8.2f} "
            f"{r['max_drawdown']:>7.1f}% "
            f"{r['sharpe_ratio']:>8.2f} "
            f"${r['total_return']:>9,.0f}  {wr_color}"
        )

print("  " + "-" * 68)
print(f"\n  Total Return (semua pair): ${total_profit:,.2f}")
print("=" * 70)
print("\n⚠️  DISCLAIMER: Hasil backtest menggunakan data simulasi.")
print("   Performance aktual bergantung pada kondisi pasar nyata.\n")
