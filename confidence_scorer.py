"""
confidence_scorer.py - Confidence Scoring System (0-100)
Entry hanya jika skor >= 60
"""
import logging
from dataclasses import dataclass, field
from typing import Dict, Tuple

from config import ENTRY_CONFIDENCE_THRESHOLD

logger = logging.getLogger(__name__)

ENTRY_THRESHOLD = ENTRY_CONFIDENCE_THRESHOLD  # Minimal skor untuk entry


@dataclass
class ConfidenceDetail:
    total_score: float = 0.0
    breakdown: Dict[str, float] = field(default_factory=dict)
    passed: bool = False
    summary: str = ""

    def to_log_string(self) -> str:
        lines = [f"📊 Confidence Score: {self.total_score:.0f}/100 ({'✅ PASS' if self.passed else '❌ FAIL'})"]
        for k, v in self.breakdown.items():
            lines.append(f"   {k}: {v:+.0f}")
        return "\n".join(lines)


class ConfidenceScorer:
    """
    Sistem penilaian kepercayaan sinyal.

    Poin:
    +20  Trend searah H1 (EMA50 > EMA200 untuk BUY / EMA50 < EMA200 untuk SELL)
    +20  Break of Structure terdeteksi
    +15  Retest valid (harga kembali ke zona OB/S-R)
    +15  Momentum kuat (MACD + RSI aligned)
    +15  Volume di atas rata-rata
    +15  Tidak ada S/R dekat yang menghalangi
    ────────────────
    Max: 100  |  Min threshold: 75
    """

    WEIGHTS = {
        "h1_trend_aligned":   20,
        "bos_detected":       20,
        "retest_valid":       15,
        "momentum_strong":    15,
        "volume_above_avg":   15,
        "no_sr_blocking":     15,
    }

    def calculate(
        self,
        signal_type: str,           # "BUY" or "SELL"
        h1_ema50: float,
        h1_ema200: float,
        bos_found: bool,
        bos_direction: str,         # "BULLISH" or "BEARISH"
        retest_found: bool,
        rsi: float,
        macd_line: float,
        macd_signal: float,
        volume_ratio: float,        # current vol / avg vol
        nearest_sr_distance_atr: float,  # jarak S/R terdekat dalam unit ATR
    ) -> ConfidenceDetail:

        detail = ConfidenceDetail()
        breakdown = {}

        # 1. H1 Trend Aligned
        if signal_type == "BUY" and h1_ema50 > h1_ema200:
            breakdown["H1 Trend Aligned"] = self.WEIGHTS["h1_trend_aligned"]
        elif signal_type == "SELL" and h1_ema50 < h1_ema200:
            breakdown["H1 Trend Aligned"] = self.WEIGHTS["h1_trend_aligned"]
        else:
            breakdown["H1 Trend Aligned"] = 0

        # 2. BOS
        bos_dir_match = (
            (signal_type == "BUY"  and bos_direction == "BULLISH") or
            (signal_type == "SELL" and bos_direction == "BEARISH")
        )
        breakdown["Break of Structure"] = self.WEIGHTS["bos_detected"] if (bos_found and bos_dir_match) else 0

        # 3. Retest Valid
        breakdown["Retest Valid"] = self.WEIGHTS["retest_valid"] if retest_found else 0

        # 4. Momentum Kuat (RSI + MACD aligned)
        rsi_bull = 45 <= rsi <= 72
        rsi_bear = 28 <= rsi <= 55
        macd_bull = macd_line > macd_signal
        macd_bear = macd_line < macd_signal

        momentum_ok = (
            (signal_type == "BUY"  and rsi_bull and macd_bull) or
            (signal_type == "SELL" and rsi_bear and macd_bear)
        )
        breakdown["Momentum Kuat"] = self.WEIGHTS["momentum_strong"] if momentum_ok else 0

        # 5. Volume di atas rata-rata
        breakdown["Volume > Avg"] = self.WEIGHTS["volume_above_avg"] if volume_ratio >= 1.2 else 0

        # 6. Tidak ada S/R menghalangi (jarak > 1.5 ATR)
        breakdown["No S/R Blocking"] = self.WEIGHTS["no_sr_blocking"] if nearest_sr_distance_atr >= 1.5 else 0

        total = sum(breakdown.values())
        passed = total >= ENTRY_THRESHOLD

        detail.total_score = total
        detail.breakdown   = breakdown
        detail.passed      = passed
        detail.summary     = (
            f"Score {total:.0f}/100 – {'ENTRY DIIZINKAN ✅' if passed else f'TOLAK (min {ENTRY_THRESHOLD}) ❌'}"
        )

        return detail


# Singleton
confidence_scorer = ConfidenceScorer()
