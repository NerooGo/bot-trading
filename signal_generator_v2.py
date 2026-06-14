"""
signal_generator_v2.py - Enhanced Signal Generator
Mengintegrasikan semua filter baru:
  - Multi Timeframe Filter (H1 EMA50/200 sebagai penjaga utama)
  - Session Filter
  - Volatility Filter (ATR)
  - Confidence Scoring System (min 75)
  - Entry Quality Filter (ADX, spread, body candle)
  - Output lengkap dengan reason entry
"""
import logging
from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict, Any, List

import numpy as np
import pandas as pd

from signal_generator import (
    TechnicalAnalysis, SMCAnalysis, SignalResult,
    SignalGenerator as BaseSignalGenerator
)
from confidence_scorer import confidence_scorer, ConfidenceDetail
from filters import (
    session_filter, news_filter,
    volatility_filter, entry_quality_filter
)
from config import (
    EMA_SLOW, EMA_TREND, ATR_PERIOD,
    ADX_PERIOD, ADX_MIN_TREND,
    MAX_SPREAD_PIPS, SYMBOL_DIGITS,
    ATR_MULTIPLIER_SL, MIN_RISK_REWARD,
    ENTRY_CONFIDENCE_THRESHOLD,
    AI_PROBABILITY_FILTER_ENABLED,
    STRICT_TREND_GUARD,
)

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
#  Threshold override (lebih ketat dari default)
# ──────────────────────────────────────────────
H1_EMA_FAST  = 50
H1_EMA_SLOW  = 200
MIN_CONFIDENCE_SCORE = ENTRY_CONFIDENCE_THRESHOLD


@dataclass
class EnhancedSignalResult(SignalResult):
    """Diperluas dengan detail filter lengkap"""
    session_info: str     = ""
    news_info: str        = ""
    volatility_info: str  = ""
    quality_info: str     = ""
    confidence_detail: Optional[ConfidenceDetail] = None
    h1_ema50: float       = 0.0
    h1_ema200: float      = 0.0
    filter_log: List[str] = field(default_factory=list)

    def get_full_entry_reason(self) -> str:
        """Format lengkap alasan entry untuk log"""
        lines = [
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"📌 {self.pair} | {self.signal_type} | TF: {self.timeframe}",
            f"💰 Entry: {self.entry_price} | SL: {self.stop_loss} | TP: {self.take_profit}",
            f"📐 Risk/Reward: 1:{self.risk_reward:.1f}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "🔍 ALASAN ENTRY:",
            f"  📊 Trend H1   : {'✅ Aligned' if self.details.get('h1_trend_ok') else '❌ Against'}  (EMA50={'>' if self.h1_ema50 > self.h1_ema200 else '<'}EMA200)",
            f"  💥 BOS        : {'✅' if self.details.get('bos') else '❌'}  ChoCH: {'✅' if self.details.get('choch') else '❌'}",
            f"  📈 ATR        : {self.volatility_info}",
            f"  📉 ADX        : {self.details.get('adx', 0):.1f} ({'Trending ✅' if self.details.get('adx', 0) >= ADX_MIN_TREND else 'Sideways ❌'})",
            f"  🎯 Confidence : {self.confidence_score:.0f}/100 ({'✅' if self.confidence_score >= MIN_CONFIDENCE_SCORE else '❌'})",
            f"  🤖 AI Prob    : {self.details.get('ai_probability', 0)*100:.1f}% ({'✅' if self.details.get('ai_probability', 0) >= 0.70 else '⏳ Low'})",
            f"  ⏰ Session    : {self.session_info}",
        ]
        if self.confidence_detail:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append("📋 Breakdown Skor:")
            for k, v in self.confidence_detail.breakdown.items():
                icon = "✅" if v > 0 else "➖"
                lines.append(f"  {icon} {k}: {v:+.0f}")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)


class EnhancedSignalGenerator(BaseSignalGenerator):
    """Signal generator dengan semua filter terintegrasi"""

    def __init__(self):
        super().__init__()
        self.ta  = TechnicalAnalysis()
        self.smc = SMCAnalysis()

    # ──────────────────────────────────────────
    #  Utility: MTF EMA filter
    # ──────────────────────────────────────────
    def _get_h1_ema_filter(self, df_h1: pd.DataFrame) -> Tuple[bool, bool, float, float]:
        """
        Return (allow_buy, allow_sell, ema50, ema200)
        BUY  : EMA50 > EMA200 di H1
        SELL : EMA50 < EMA200 di H1
        """
        try:
            close    = df_h1["Close"]
            ema50    = self.ta.ema(close, H1_EMA_FAST).iloc[-1]
            ema200   = self.ta.ema(close, H1_EMA_SLOW).iloc[-1]
            allow_buy  = ema50 > ema200
            allow_sell = ema50 < ema200
            return allow_buy, allow_sell, ema50, ema200
        except Exception as e:
            logger.error(f"H1 EMA filter error: {e}")
            return True, True, 0.0, 0.0

    # ──────────────────────────────────────────
    #  Utility: Retest Detection
    # ──────────────────────────────────────────
    def _detect_retest(self, df: pd.DataFrame, signal_type: str, atr: float) -> bool:
        """Deteksi apakah harga melakukan retest ke zona OB/S-R"""
        try:
            sr = self.smc.find_support_resistance(df)
            current = df["Close"].iloc[-1]
            if signal_type == "BUY" and sr["support"]:
                return abs(current - sr["support"][0]) <= atr * 0.8
            if signal_type == "SELL" and sr["resistance"]:
                return abs(current - sr["resistance"][0]) <= atr * 0.8
        except Exception:
            pass
        return False

    # ──────────────────────────────────────────
    #  Main: generate_signal_v2
    # ──────────────────────────────────────────
    def generate_signal_v2(
        self,
        pair: str,
        df_m5: pd.DataFrame,
        df_m15: pd.DataFrame,
        df_h1: pd.DataFrame,
        current_spread: float = 0.0,
        ai_probability: float = 0.0,   # dari ai_model, 0-1
    ) -> EnhancedSignalResult:

        filter_log = []

        def _empty(reason: str) -> EnhancedSignalResult:
            return EnhancedSignalResult(
                pair=pair, signal_type="NONE",
                entry_price=df_m5["Close"].iloc[-1] if len(df_m5) else 0,
                stop_loss=0, take_profit=0,
                confidence_score=0,
                reason=reason,
                filter_log=filter_log + [f"❌ {reason}"]
            )

        # ── 1. Session Filter ──
        sess_ok, sess_msg = session_filter.is_trading_allowed()
        filter_log.append(f"{'✅' if sess_ok else '❌'} Session: {sess_msg}")
        if not sess_ok:
            return _empty(sess_msg)

        # ── 2. News Filter ──
        news_ok, news_msg = news_filter.is_news_safe()
        filter_log.append(f"{'✅' if news_ok else '❌'} News: {news_msg}")
        if not news_ok:
            return _empty(news_msg)

        # ── 3. Data sufficiency ──
        if len(df_m5) < 100 or len(df_m15) < 100 or len(df_h1) < 60:
            return _empty("Data tidak cukup")

        # ── 4. H1 MTF Trend Filter ──
        allow_buy, allow_sell, h1_ema50, h1_ema200 = self._get_h1_ema_filter(df_h1)
        filter_log.append(
            f"📊 H1 EMA50={h1_ema50:.4f} {'>' if h1_ema50>h1_ema200 else '<'} EMA200={h1_ema200:.4f}"
        )

        # ── 5. ADX / Sideways Check ──
        adx_series = self.ta.adx(df_m15["High"], df_m15["Low"], df_m15["Close"], ADX_PERIOD)
        adx_val    = adx_series.iloc[-1]
        filter_log.append(f"{'✅' if adx_val >= ADX_MIN_TREND else '❌'} ADX={adx_val:.1f}")
        if adx_val < ADX_MIN_TREND:
            return _empty(f"Sideways – ADX={adx_val:.1f} < {ADX_MIN_TREND}")

        # ── 6. ATR Volatility Filter ──
        atr_series  = self.ta.atr(df_m15["High"], df_m15["Low"], df_m15["Close"], ATR_PERIOD)
        atr_current = atr_series.iloc[-1]
        atr_list    = atr_series.tail(20).tolist()
        vol_ok, vol_msg = volatility_filter.is_volatility_sufficient(atr_current, atr_list)
        filter_log.append(f"{'✅' if vol_ok else '❌'} Volatility: {vol_msg}")
        if not vol_ok:
            return _empty(vol_msg)

        # ── 7. Entry Quality Filter ──
        last = df_m5.iloc[-1]
        digits = SYMBOL_DIGITS.get(pair, 5)
        max_sp = MAX_SPREAD_PIPS.get(pair, 25)
        eq_ok, eq_msg = entry_quality_filter.check_entry_quality(
            open_=last["Open"], high=last["High"],
            low=last["Low"], close=last["Close"],
            atr=atr_current, spread=current_spread,
            max_spread=max_sp, adx=adx_val
        )
        filter_log.append(f"{'✅' if eq_ok else '❌'} Quality: {eq_msg}")
        if not eq_ok:
            return _empty(eq_msg)

        # ── 8. Generate base signal (from parent) ──
        base = super().generate_signal(pair, df_m5, df_m15, df_h1)
        if base.signal_type == "NONE":
            filter_log.append(f"❌ Base signal: {base.reason}")
            return _empty(base.reason)

        signal_type = base.signal_type  # "BUY" or "SELL"

        # ── 9. Trend Guard ──
        is_trend_aligned = allow_buy if signal_type == "BUY" else allow_sell
        if STRICT_TREND_GUARD and signal_type == "BUY" and not allow_buy:
            return _empty("H1 bearish – BUY diblokir (EMA50 < EMA200)")
        if STRICT_TREND_GUARD and signal_type == "SELL" and not allow_sell:
            return _empty("H1 bullish – SELL diblokir (EMA50 > EMA200)")
        filter_log.append(
            f"{'✅' if is_trend_aligned else '⚠️'} Trend MTF: "
            f"{signal_type} {'aligned' if is_trend_aligned else 'counter-trend, lanjut via confidence'}"
        )

        # ── 10. Indicators for confidence ──
        rsi_val    = self.ta.rsi(df_m15["Close"]).iloc[-1]
        macd_line, macd_sig, _ = self.ta.macd(df_m15["Close"])
        macd_v, macd_s = macd_line.iloc[-1], macd_sig.iloc[-1]

        vol_col = df_m15.get("Volume") if "Volume" in df_m15.columns else None
        vol_ratio = 1.0
        if vol_col is not None and vol_col.sum() > 0:
            vol_avg = vol_col.rolling(20).mean().iloc[-1]
            vol_ratio = vol_col.iloc[-1] / vol_avg if vol_avg > 0 else 1.0

        bos_found, bos_dir, _ = self.smc.detect_bos(df_m15)
        sr          = self.smc.find_support_resistance(df_m15)
        retest_ok   = self._detect_retest(df_m15, signal_type, atr_current)

        # Jarak S/R terdekat dalam unit ATR
        current_price = df_m5["Close"].iloc[-1]
        sr_distances  = []
        if signal_type == "BUY" and sr["resistance"]:
            sr_distances.append(abs(current_price - sr["resistance"][0]) / atr_current)
        if signal_type == "SELL" and sr["support"]:
            sr_distances.append(abs(current_price - sr["support"][0]) / atr_current)
        nearest_sr_atr = min(sr_distances) if sr_distances else 99.0

        # ── 11. Confidence Scoring ──
        conf_detail = confidence_scorer.calculate(
            signal_type=signal_type,
            h1_ema50=h1_ema50, h1_ema200=h1_ema200,
            bos_found=bos_found, bos_direction=bos_dir,
            retest_found=retest_ok,
            rsi=rsi_val,
            macd_line=macd_v, macd_signal=macd_sig.iloc[-1],
            volume_ratio=vol_ratio,
            nearest_sr_distance_atr=nearest_sr_atr,
        )
        filter_log.append(f"{'✅' if conf_detail.passed else '❌'} {conf_detail.summary}")

        if not conf_detail.passed:
            return _empty(f"Confidence {conf_detail.total_score:.0f} < {MIN_CONFIDENCE_SCORE}")

        # ── 12. AI Probability Filter ──
        if AI_PROBABILITY_FILTER_ENABLED and ai_probability > 0 and ai_probability < 0.50:
            filter_log.append(f"❌ AI prob terlalu rendah: {ai_probability*100:.1f}%")
            return _empty(f"AI probabilitas {ai_probability*100:.1f}% < 50%")
        filter_log.append(
            f"{'✅' if AI_PROBABILITY_FILTER_ENABLED else 'ℹ️'} "
            f"AI prob: {ai_probability*100:.1f}%"
            f"{'' if AI_PROBABILITY_FILTER_ENABLED else ' (tidak memblokir)'}"
        )

        # ── 13. Final SL/TP (TP = 2×SL) ──
        sl, tp = self.calculate_sl_tp(df_m15, signal_type, current_price, pair)
        risk_dist = abs(current_price - sl)
        tp_2r     = current_price + (2 * risk_dist if signal_type == "BUY" else -(2 * risk_dist))

        # ── 14. Build Enhanced Result ──
        choch_found, choch_dir, _ = self.smc.detect_choch(df_m15)
        liq_found, liq_dir, _     = self.smc.detect_liquidity_grab(df_m15)

        reasons = []
        if bos_found:   reasons.append(f"BOS {bos_dir}")
        if choch_found: reasons.append(f"ChoCH {choch_dir}")
        if liq_found:   reasons.append(f"LiqGrab {liq_dir}")
        if retest_ok:   reasons.append("Retest ✅")
        reasons += [
            f"H1={'Bull' if h1_ema50>h1_ema200 else 'Bear'}",
            f"ADX={adx_val:.0f}",
            f"Conf={conf_detail.total_score:.0f}",
            f"AI={ai_probability*100:.0f}%",
            f"RR=1:{abs(tp_2r-current_price)/risk_dist:.1f}" if risk_dist > 0 else "",
        ]

        result = EnhancedSignalResult(
            pair=pair,
            signal_type=signal_type,
            entry_price=current_price,
            stop_loss=sl,
            take_profit=round(tp_2r, digits),
            confidence_score=round(conf_detail.total_score, 1),
            trend_score=base.trend_score,
            momentum_score=base.momentum_score,
            smc_score=base.smc_score,
            volume_score=base.volume_score,
            risk_reward=round(abs(tp_2r - current_price) / risk_dist, 2) if risk_dist > 0 else 0,
            reason=" | ".join(r for r in reasons if r),
            timeframe="M15",
            details={
                **base.details,
                "h1_trend_ok": allow_buy if signal_type=="BUY" else allow_sell,
                "ai_probability": ai_probability,
                "adx": adx_val,
                "rsi": rsi_val,
                "bos": bos_found,
                "choch": choch_found,
                "retest": retest_ok,
                "vol_ratio": vol_ratio,
                "atr_current": atr_current,
            },
            session_info=sess_msg,
            news_info=news_msg,
            volatility_info=vol_msg,
            quality_info=eq_msg,
            confidence_detail=conf_detail,
            h1_ema50=h1_ema50,
            h1_ema200=h1_ema200,
            filter_log=filter_log,
        )
        return result


# Singleton
enhanced_signal_generator = EnhancedSignalGenerator()
