"""
train_from_backtest.py
======================
Training model AI menggunakan hasil backtest MT5.

Cara pakai:
  python train_from_backtest.py

Script ini:
1. Baca file CSV hasil backtest di folder data/
2. Konversi ke format training
3. Train model XGBoost untuk setiap pair
4. Simpan model ke folder models/
"""

import os
import sys
import glob
import logging
import pandas as pd
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def load_backtest_csv(pair: str, data_dir: str = "data") -> pd.DataFrame:
    """Cari dan load file CSV backtest untuk pair tertentu."""
    # Cari file dengan berbagai format nama
    patterns = [
        f"{data_dir}/backtest_mt5_{pair}_*.csv",
        f"{data_dir}/backtest_{pair}_*.csv",
        f"{data_dir}/*{pair}*.csv",
    ]
    files = []
    for p in patterns:
        files += glob.glob(p)

    if not files:
        return pd.DataFrame()

    # Pakai file terbaru
    latest = sorted(files)[-1]
    logger.info(f"  📂  Membaca: {latest}")
    df = pd.read_csv(latest)
    return df


def csv_to_training_data(df: pd.DataFrame, pair: str) -> list:
    """
    Konversi DataFrame CSV backtest ke format training AI model.

    Kolom CSV backtest: open_time, close_time, pair, type,
                        entry, exit, sl, tp, lot, profit,
                        reason, confidence
    """
    records = []
    for _, row in df.iterrows():
        try:
            profit = float(row.get("profit", 0))
            entry  = float(row.get("entry", 0))
            sl     = float(row.get("sl", 0))
            tp     = float(row.get("tp", 0))

            # Hitung risk reward
            sl_dist = abs(entry - sl) if sl else 0
            tp_dist = abs(entry - tp) if tp else 0
            rr = round(tp_dist / sl_dist, 2) if sl_dist > 0 else 2.0

            # Parse waktu
            try:
                t = pd.to_datetime(row.get("open_time", ""))
                hour = t.hour
                day  = t.weekday()
            except Exception:
                hour, day = 12, 2

            records.append({
                "confidence_score": float(row.get("confidence", 70)),
                "trend_score":      float(row.get("confidence", 70)),
                "momentum_score":   float(row.get("confidence", 70)),
                "smc_score":        float(row.get("confidence", 70)),
                "volume_score":     50.0,
                "risk_reward":      rr,
                "trade_type":       str(row.get("type", "BUY")),
                "is_buy":           1 if str(row.get("type", "")).upper() == "BUY" else 0,
                "lot_size":         float(row.get("lot", 0.01)),
                "hour":             hour,
                "day":              day,
                "profit":           profit,
                # Label: 1 = profit, 0 = loss
                "label":            1 if profit > 0 else 0,
            })
        except Exception as e:
            continue

    return records


def train_model_for_pair(pair: str, records: list) -> bool:
    """Train model AI untuk satu pair."""
    from ai_model import AIModel
    from config import MIN_TRAINING_SAMPLES

    if len(records) < MIN_TRAINING_SAMPLES:
        logger.warning(
            f"  ⚠️  {pair}: data kurang ({len(records)} < {MIN_TRAINING_SAMPLES}). "
            f"Butuh minimal {MIN_TRAINING_SAMPLES} trade."
        )
        return False

    model = AIModel(pair)
    success = model.train(records)

    if success:
        metrics = model.metrics
        logger.info(
            f"  ✅  {pair} berhasil ditraining\n"
            f"      Accuracy : {metrics.get('accuracy', 0):.1%}\n"
            f"      Precision: {metrics.get('precision', 0):.1%}\n"
            f"      F1 Score : {metrics.get('f1', 0):.1%}\n"
            f"      Samples  : {metrics.get('training_samples', 0)}"
        )
    else:
        logger.error(f"  ❌  {pair} training gagal.")

    return success


def main():
    print("\n" + "=" * 60)
    print("  🤖  TRAINING AI MODEL DARI DATA BACKTEST MT5")
    print("=" * 60)

    from config import TRADING_PAIRS
    os.makedirs("models", exist_ok=True)

    results = {}

    for pair in TRADING_PAIRS:
        print(f"\n[{pair}]")
        df = load_backtest_csv(pair)

        if df.empty:
            logger.warning(
                f"  ⚠️  Tidak ada file CSV backtest untuk {pair}.\n"
                f"     Jalankan dulu: python run_backtest_mt5.py --pair {pair}"
            )
            results[pair] = False
            continue

        logger.info(f"  📊  {len(df)} trade ditemukan di CSV")

        # Cek distribusi win/loss
        wins   = (df["profit"] > 0).sum() if "profit" in df.columns else 0
        losses = (df["profit"] <= 0).sum() if "profit" in df.columns else 0
        logger.info(f"  📈  Win: {wins} | Loss: {losses} | WR: {wins/(wins+losses)*100:.1f}%")

        records = csv_to_training_data(df, pair)
        ok = train_model_for_pair(pair, records)
        results[pair] = ok

    # Ringkasan
    print("\n" + "=" * 60)
    print("  📋  RINGKASAN TRAINING")
    print("=" * 60)
    for pair, ok in results.items():
        status = "✅ Berhasil" if ok else "❌ Gagal/Skip"
        print(f"  {pair:<10} {status}")

    success_count = sum(results.values())
    print(f"\n  {success_count}/{len(results)} model berhasil ditraining")

    if success_count > 0:
        print("\n✅ Model tersimpan di folder: models/")
        print("   Sekarang jalankan bot:")
        print("   python main.py full\n")
    else:
        print("\n⚠️  Tidak ada model yang berhasil ditraining.")
        print("   Pastikan kamu sudah menjalankan backtest MT5 dulu:")
        print("   python run_backtest_mt5.py\n")


if __name__ == "__main__":
    main()
