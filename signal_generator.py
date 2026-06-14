"""
signal_generator.py - Generator Sinyal Trading
Menggunakan kombinasi SMC, Price Action, Trend Following
"""
import logging
from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict, Any, List

import numpy as np
import pandas as pd

from config import (
    EMA_FAST, EMA_MEDIUM, EMA_SLOW, EMA_TREND,
    RSI_PERIOD, RSI_OVERBOUGHT, RSI_OVERSOLD,
    MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    ATR_PERIOD, ATR_MULTIPLIER_SL, ATR_MULTIPLIER_TP,
    ADX_PERIOD, ADX_MIN_TREND, VOLUME_MA_PERIOD,
    MIN_VOLUME_RATIO, SMC_LOOKBACK, BOS_THRESHOLD,
    CHOCH_THRESHOLD, LIQUIDITY_GRAB_PIPS, MIN_RISK_REWARD,
    SYMBOL_DIGITS
)

logger = logging.getLogger(__name__)


@dataclass
class SignalResult:
    """Hasil analisis sinyal"""
    pair: str
    signal_type: str          # BUY, SELL, NONE
    entry_price: float
    stop_loss: float
    take_profit: float
    confidence_score: float
    trend_score: float = 0.0
    momentum_score: float = 0.0
    smc_score: float = 0.0
    volume_score: float = 0.0
    risk_reward: float = 0.0
    reason: str = ""
    timeframe: str = "M15"
    details: Dict = field(default_factory=dict)


class TechnicalAnalysis:
    """Kalkulasi indikator teknikal"""

    @staticmethod
    def ema(series: pd.Series, period: int) -> pd.Series:
        return series.ewm(span=period, adjust=False).mean()

    @staticmethod
    def rsi(close: pd.Series, period: int = 14) -> pd.Series:
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
        avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        return 100 - (100 / (1 + rs))

    @staticmethod
    def macd(close: pd.Series, fast=12, slow=26, signal=9) -> Tuple[pd.Series, pd.Series, pd.Series]:
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        return macd_line, signal_line, histogram

    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.ewm(span=period, adjust=False).mean()

    @staticmethod
    def adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

        atr_val = TechnicalAnalysis.atr(high, low, close, period)
        plus_di = 100 * (plus_dm.ewm(span=period, adjust=False).mean() / atr_val)
        minus_di = 100 * (minus_dm.ewm(span=period, adjust=False).mean() / atr_val)

        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)
        return dx.ewm(span=period, adjust=False).mean()

    @staticmethod
    def bollinger_bands(close: pd.Series, period: int = 20, std: float = 2.0):
        sma = close.rolling(period).mean()
        std_dev = close.rolling(period).std()
        upper = sma + std * std_dev
        lower = sma - std * std_dev
        return upper, sma, lower

    @staticmethod
    def stochastic(high: pd.Series, low: pd.Series, close: pd.Series, k=14, d=3) -> Tuple[pd.Series, pd.Series]:
        lowest_low = low.rolling(k).min()
        highest_high = high.rolling(k).max()
        k_percent = 100 * (close - lowest_low) / (highest_high - lowest_low).replace(0, np.nan)
        d_percent = k_percent.rolling(d).mean()
        return k_percent, d_percent


class SMCAnalysis:
    """Analisis Smart Money Concept"""

    def __init__(self, lookback: int = SMC_LOOKBACK):
        self.lookback = lookback

    def find_swing_highs_lows(self, df: pd.DataFrame, n: int = 5) -> Tuple[pd.Series, pd.Series]:
        """Temukan swing high dan low"""
        swing_highs = pd.Series(False, index=df.index)
        swing_lows = pd.Series(False, index=df.index)

        for i in range(n, len(df) - n):
            high = df['High'].iloc[i]
            low = df['Low'].iloc[i]

            is_swing_high = all(high >= df['High'].iloc[i - j] for j in range(1, n + 1)) and \
                            all(high >= df['High'].iloc[i + j] for j in range(1, n + 1))
            is_swing_low = all(low <= df['Low'].iloc[i - j] for j in range(1, n + 1)) and \
                           all(low <= df['Low'].iloc[i + j] for j in range(1, n + 1))

            swing_highs.iloc[i] = is_swing_high
            swing_lows.iloc[i] = is_swing_low

        return swing_highs, swing_lows

    def detect_bos(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """Deteksi Break of Structure"""
        if len(df) < self.lookback:
            return False, "", 0

        recent_df = df.tail(self.lookback)
        swing_highs, swing_lows = self.find_swing_highs_lows(recent_df)

        current_close = recent_df['Close'].iloc[-1]
        sh_prices = recent_df['High'][swing_highs].tolist()
        sl_prices = recent_df['Low'][swing_lows].tolist()

        bos_bullish = False
        bos_bearish = False
        bos_level = 0

        if sh_prices:
            last_sh = sh_prices[-1]
            if current_close > last_sh * (1 + BOS_THRESHOLD):
                bos_bullish = True
                bos_level = last_sh

        if sl_prices:
            last_sl = sl_prices[-1]
            if current_close < last_sl * (1 - BOS_THRESHOLD):
                bos_bearish = True
                bos_level = last_sl

        if bos_bullish:
            return True, "BULLISH", bos_level
        if bos_bearish:
            return True, "BEARISH", bos_level

        return False, "", 0

    def detect_choch(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """Deteksi Change of Character"""
        if len(df) < self.lookback:
            return False, "", 0

        recent_df = df.tail(self.lookback)
        swing_highs, swing_lows = self.find_swing_highs_lows(recent_df)

        sh_prices = recent_df['High'][swing_highs].tolist()
        sl_prices = recent_df['Low'][swing_lows].tolist()

        if len(sh_prices) < 2 or len(sl_prices) < 2:
            return False, "", 0

        current_close = recent_df['Close'].iloc[-1]
        choch_level = 0

        # Bullish ChoCH: Higher lows pattern breaks bearish structure
        if sl_prices[-1] > sl_prices[-2]:  # Higher low
            if current_close > sh_prices[-1] * (1 + CHOCH_THRESHOLD):
                return True, "BULLISH", sh_prices[-1]

        # Bearish ChoCH: Lower highs pattern breaks bullish structure
        if sh_prices[-1] < sh_prices[-2]:  # Lower high
            if current_close < sl_prices[-1] * (1 - CHOCH_THRESHOLD):
                return True, "BEARISH", sl_prices[-1]

        return False, "", 0

    def detect_liquidity_grab(self, df: pd.DataFrame) -> Tuple[bool, str, float]:
        """Deteksi Liquidity Grab (Stop Hunt)"""
        if len(df) < 20:
            return False, "", 0

        recent = df.tail(20)
        current = recent.iloc[-1]
        prev_candles = recent.iloc[:-1]

        # Cek swing high liquidity grab (bearish)
        recent_high = prev_candles['High'].max()
        if (current['High'] > recent_high and
                current['Close'] < recent_high):
            return True, "BEARISH", current['High']

        # Cek swing low liquidity grab (bullish)
        recent_low = prev_candles['Low'].min()
        if (current['Low'] < recent_low and
                current['Close'] > recent_low):
            return True, "BULLISH", current['Low']

        return False, "", 0

    def find_order_blocks(self, df: pd.DataFrame) -> List[Dict]:
        """Temukan Order Blocks"""
        blocks = []
        if len(df) < 30:
            return blocks

        for i in range(1, len(df) - 5):
            candle = df.iloc[i]
            body = abs(candle['Close'] - candle['Open'])
            candle_range = candle['High'] - candle['Low']

            if candle_range == 0:
                continue

            # Bearish Order Block (before strong bullish move)
            if candle['Close'] < candle['Open']:  # Bearish candle
                next_candles = df.iloc[i + 1:i + 6]
                if len(next_candles) > 0:
                    next_move = next_candles['Close'].max() - candle['Low']
                    if next_move > candle_range * 2:
                        blocks.append({
                            'type': 'BEARISH_OB',
                            'high': candle['High'],
                            'low': candle['Low'],
                            'index': i
                        })

            # Bullish Order Block (before strong bearish move)
            elif candle['Close'] > candle['Open']:  # Bullish candle
                next_candles = df.iloc[i + 1:i + 6]
                if len(next_candles) > 0:
                    next_move = candle['High'] - next_candles['Close'].min()
                    if next_move > candle_range * 2:
                        blocks.append({
                            'type': 'BULLISH_OB',
                            'high': candle['High'],
                            'low': candle['Low'],
                            'index': i
                        })

        return blocks[-5:] if len(blocks) > 5 else blocks

    def find_support_resistance(self, df: pd.DataFrame, n_levels: int = 5) -> Dict:
        """Temukan level Support dan Resistance"""
        if len(df) < 50:
            return {"support": [], "resistance": []}

        highs = df['High'].values
        lows = df['Low'].values
        closes = df['Close'].values

        # Cluster price levels
        all_levels = list(highs[-50:]) + list(lows[-50:])
        tolerance = np.std(closes) * 0.5

        clusters = []
        used = [False] * len(all_levels)

        for i, level in enumerate(all_levels):
            if used[i]:
                continue
            cluster = [level]
            for j, other in enumerate(all_levels):
                if not used[j] and i != j:
                    if abs(level - other) <= tolerance:
                        cluster.append(other)
                        used[j] = True
            if len(cluster) >= 2:
                clusters.append(np.mean(cluster))
            used[i] = True

        current_price = closes[-1]
        clusters.sort()

        support = sorted([c for c in clusters if c < current_price], reverse=True)[:n_levels]
        resistance = sorted([c for c in clusters if c > current_price])[:n_levels]

        return {"support": support, "resistance": resistance}


class SignalGenerator:
    """Generator utama untuk sinyal trading"""

    def __init__(self):
        self.ta = TechnicalAnalysis()
        self.smc = SMCAnalysis()

    def calculate_trend_score(self, df: pd.DataFrame) -> Tuple[float, str]:
        """Hitung skor trend (0-100)"""
        try:
            close = df['Close']
            high = df['High']
            low = df['Low']

            ema9 = self.ta.ema(close, EMA_FAST)
            ema21 = self.ta.ema(close, EMA_MEDIUM)
            ema50 = self.ta.ema(close, EMA_SLOW)
            ema200 = self.ta.ema(close, EMA_TREND)

            current_price = close.iloc[-1]
            e9 = ema9.iloc[-1]
            e21 = ema21.iloc[-1]
            e50 = ema50.iloc[-1]
            e200 = ema200.iloc[-1]

            adx = self.ta.adx(high, low, close, ADX_PERIOD)
            adx_val = adx.iloc[-1]

            score = 0
            direction = "NEUTRAL"

            # EMA alignment bullish
            if e9 > e21 > e50:
                score += 30
                direction = "BULLISH"
            elif e9 < e21 < e50:
                score += 30
                direction = "BEARISH"

            # Price vs EMA200
            if current_price > e200:
                if direction == "BULLISH":
                    score += 20
            else:
                if direction == "BEARISH":
                    score += 20

            # ADX strength
            if adx_val > 40:
                score += 30
            elif adx_val > ADX_MIN_TREND:
                score += 15
            else:
                score -= 20  # Sideways market

            # Price momentum
            price_change = (close.iloc[-1] - close.iloc[-5]) / close.iloc[-5] * 100
            if direction == "BULLISH" and price_change > 0:
                score += min(20, abs(price_change) * 5)
            elif direction == "BEARISH" and price_change < 0:
                score += min(20, abs(price_change) * 5)

            return max(0, min(100, score)), direction

        except Exception as e:
            logger.error(f"❌ Error kalkulasi trend score: {e}")
            return 0, "NEUTRAL"

    def calculate_momentum_score(self, df: pd.DataFrame) -> Tuple[float, str]:
        """Hitung skor momentum (0-100)"""
        try:
            close = df['Close']
            high = df['High']
            low = df['Low']

            rsi = self.ta.rsi(close, RSI_PERIOD)
            macd_line, signal_line, histogram = self.ta.macd(close, MACD_FAST, MACD_SLOW, MACD_SIGNAL)
            stoch_k, stoch_d = self.ta.stochastic(high, low, close)

            rsi_val = rsi.iloc[-1]
            macd_val = macd_line.iloc[-1]
            signal_val = signal_line.iloc[-1]
            hist_val = histogram.iloc[-1]
            hist_prev = histogram.iloc[-2]
            stoch_k_val = stoch_k.iloc[-1]
            stoch_d_val = stoch_d.iloc[-1]

            score = 0
            direction = "NEUTRAL"

            # RSI
            if 50 < rsi_val < RSI_OVERBOUGHT:
                score += 25
                direction = "BULLISH"
            elif RSI_OVERSOLD < rsi_val < 50:
                score += 25
                direction = "BEARISH"
            elif rsi_val >= RSI_OVERBOUGHT:
                direction = "BEARISH"  # Overbought = potential reversal
                score += 10
            elif rsi_val <= RSI_OVERSOLD:
                direction = "BULLISH"  # Oversold = potential reversal
                score += 10

            # MACD
            if macd_val > signal_val:
                if direction in ["BULLISH", "NEUTRAL"]:
                    score += 30
                    direction = "BULLISH"
            else:
                if direction in ["BEARISH", "NEUTRAL"]:
                    score += 30
                    direction = "BEARISH"

            # MACD histogram increasing
            if direction == "BULLISH" and hist_val > hist_prev > 0:
                score += 15
            elif direction == "BEARISH" and hist_val < hist_prev < 0:
                score += 15

            # Stochastic
            if stoch_k_val > stoch_d_val and stoch_k_val > 50:
                if direction == "BULLISH":
                    score += 15
            elif stoch_k_val < stoch_d_val and stoch_k_val < 50:
                if direction == "BEARISH":
                    score += 15

            # RSI divergence check (simplified)
            if rsi_val > 45 and direction == "BULLISH":
                score += 15
            elif rsi_val < 55 and direction == "BEARISH":
                score += 15

            return max(0, min(100, score)), direction

        except Exception as e:
            logger.error(f"❌ Error kalkulasi momentum score: {e}")
            return 0, "NEUTRAL"

    def calculate_smc_score(self, df: pd.DataFrame) -> Tuple[float, str]:
        """Hitung skor SMC (0-100)"""
        try:
            score = 0
            direction = "NEUTRAL"
            reasons = []

            # Break of Structure
            bos_found, bos_dir, bos_level = self.smc.detect_bos(df)
            if bos_found:
                score += 25
                direction = bos_dir
                reasons.append(f"BOS {bos_dir}")

            # Change of Character
            choch_found, choch_dir, choch_level = self.smc.detect_choch(df)
            if choch_found:
                score += 30
                if direction == "NEUTRAL":
                    direction = choch_dir
                elif direction == choch_dir:
                    score += 10  # Konfirmasi
                reasons.append(f"ChoCH {choch_dir}")

            # Liquidity Grab
            liq_found, liq_dir, liq_level = self.smc.detect_liquidity_grab(df)
            if liq_found:
                score += 25
                if direction == "NEUTRAL":
                    direction = liq_dir
                elif direction == liq_dir:
                    score += 10
                reasons.append(f"Liquidity Grab {liq_dir}")

            # Support/Resistance proximity
            sr = self.smc.find_support_resistance(df)
            current_price = df['Close'].iloc[-1]
            atr = self.ta.atr(df['High'], df['Low'], df['Close'], ATR_PERIOD).iloc[-1]

            if sr['support'] and direction == "BULLISH":
                nearest_support = sr['support'][0]
                if abs(current_price - nearest_support) < atr * 0.5:
                    score += 20
                    reasons.append("Near Support")

            if sr['resistance'] and direction == "BEARISH":
                nearest_resistance = sr['resistance'][0]
                if abs(current_price - nearest_resistance) < atr * 0.5:
                    score += 20
                    reasons.append("Near Resistance")

            return max(0, min(100, score)), direction

        except Exception as e:
            logger.error(f"❌ Error kalkulasi SMC score: {e}")
            return 0, "NEUTRAL"

    def calculate_volume_score(self, df: pd.DataFrame) -> float:
        """Hitung skor volume (0-100)"""
        try:
            if 'Volume' not in df.columns or df['Volume'].sum() == 0:
                return 50  # Neutral jika tidak ada data volume

            volume = df['Volume']
            vol_ma = volume.rolling(VOLUME_MA_PERIOD).mean()

            current_vol = volume.iloc[-1]
            avg_vol = vol_ma.iloc[-1]

            if avg_vol == 0:
                return 50

            vol_ratio = current_vol / avg_vol

            if vol_ratio >= MIN_VOLUME_RATIO * 2:
                return 100
            elif vol_ratio >= MIN_VOLUME_RATIO * 1.5:
                return 80
            elif vol_ratio >= MIN_VOLUME_RATIO:
                return 65
            elif vol_ratio >= 0.8:
                return 50
            else:
                return 30

        except Exception as e:
            logger.error(f"❌ Error kalkulasi volume score: {e}")
            return 50

    def is_sideways_market(self, df: pd.DataFrame) -> bool:
        """Deteksi market sideways"""
        try:
            high = df['High']
            low = df['Low']
            close = df['Close']

            adx = self.ta.adx(high, low, close, ADX_PERIOD)
            adx_val = adx.iloc[-1]

            # ADX rendah = sideways
            if adx_val < ADX_MIN_TREND:
                # Double check dengan bollinger bands width
                upper, middle, lower = self.ta.bollinger_bands(close, 20, 2)
                bb_width = (upper.iloc[-1] - lower.iloc[-1]) / middle.iloc[-1]
                avg_bb_width = (upper - lower).mean() / middle.mean()

                if bb_width < avg_bb_width * 0.7:
                    return True

            return False

        except Exception as e:
            logger.error(f"❌ Error deteksi sideways: {e}")
            return True  # Default ke sideways jika error

    def calculate_sl_tp(
        self,
        df: pd.DataFrame,
        signal_type: str,
        entry_price: float,
        pair: str
    ) -> Tuple[float, float]:
        """Hitung Stop Loss dan Take Profit"""
        try:
            atr = self.ta.atr(df['High'], df['Low'], df['Close'], ATR_PERIOD).iloc[-1]
            digits = SYMBOL_DIGITS.get(pair, 5)
            rounding = digits

            # SL dan TP berdasarkan ATR
            sl_distance = atr * ATR_MULTIPLIER_SL
            tp_distance = atr * ATR_MULTIPLIER_TP

            if signal_type == "BUY":
                # Cek swing low terdekat untuk SL
                recent_lows = df['Low'].tail(20)
                swing_low = recent_lows.min()
                sl_from_swing = entry_price - (entry_price - swing_low) * 1.1

                sl = min(entry_price - sl_distance, sl_from_swing)
                tp = entry_price + tp_distance

            elif signal_type == "SELL":
                # Cek swing high terdekat untuk SL
                recent_highs = df['High'].tail(20)
                swing_high = recent_highs.max()
                sl_from_swing = entry_price + (swing_high - entry_price) * 1.1

                sl = max(entry_price + sl_distance, sl_from_swing)
                tp = entry_price - tp_distance
            else:
                return 0, 0

            # Verifikasi RR ratio
            sl_pips = abs(entry_price - sl)
            tp_pips = abs(entry_price - tp)

            if sl_pips > 0 and (tp_pips / sl_pips) < MIN_RISK_REWARD:
                # Adjust TP untuk memenuhi minimum RR
                if signal_type == "BUY":
                    tp = entry_price + sl_pips * MIN_RISK_REWARD
                else:
                    tp = entry_price - sl_pips * MIN_RISK_REWARD

            return round(sl, rounding), round(tp, rounding)

        except Exception as e:
            logger.error(f"❌ Error kalkulasi SL/TP: {e}")
            return 0, 0

    def generate_signal(
        self,
        pair: str,
        df_m5: pd.DataFrame,
        df_m15: pd.DataFrame,
        df_h1: pd.DataFrame
    ) -> SignalResult:
        """Generate sinyal trading utama"""

        empty_signal = SignalResult(
            pair=pair,
            signal_type="NONE",
            entry_price=df_m15['Close'].iloc[-1] if len(df_m15) > 0 else 0,
            stop_loss=0,
            take_profit=0,
            confidence_score=0,
            reason="No valid signal"
        )

        try:
            if len(df_m15) < 100 or len(df_m5) < 100:
                return empty_signal

            # ---- H1: Trend Filter ----
            trend_score_h1, trend_dir_h1 = self.calculate_trend_score(df_h1)
            if trend_dir_h1 == "NEUTRAL" or trend_score_h1 < 25:
                return SignalResult(
                    pair=pair, signal_type="NONE",
                    entry_price=df_m15['Close'].iloc[-1],
                    stop_loss=0, take_profit=0,
                    confidence_score=0,
                    reason="H1 trend tidak valid"
                )

            # ---- M15: Sideways Check ----
            if self.is_sideways_market(df_m15):
                return SignalResult(
                    pair=pair, signal_type="NONE",
                    entry_price=df_m15['Close'].iloc[-1],
                    stop_loss=0, take_profit=0,
                    confidence_score=0,
                    reason="Market sideways - skip"
                )

            # ---- M15: Analisis Utama ----
            trend_score_m15, trend_dir_m15 = self.calculate_trend_score(df_m15)
            momentum_score, momentum_dir = self.calculate_momentum_score(df_m15)
            smc_score, smc_dir = self.calculate_smc_score(df_m15)
            volume_score = self.calculate_volume_score(df_m15)

            # ---- M5: Konfirmasi Entry ----
            trend_score_m5, trend_dir_m5 = self.calculate_trend_score(df_m5)
            momentum_score_m5, momentum_dir_m5 = self.calculate_momentum_score(df_m5)

            # ---- Alignment Check ----
            directions = [trend_dir_h1, trend_dir_m15, trend_dir_m5, momentum_dir, smc_dir]
            directions = [d for d in directions if d != "NEUTRAL"]

            if not directions:
                return empty_signal

            bullish_count = directions.count("BULLISH")
            bearish_count = directions.count("BEARISH")
            total = len(directions)

            direction_scores = {
                "BULLISH": 0.0,
                "BEARISH": 0.0,
            }
            weighted_directions = [
                (trend_dir_h1, trend_score_h1, 0.20),
                (trend_dir_m15, trend_score_m15, 0.25),
                (trend_dir_m5, trend_score_m5, 0.20),
                (momentum_dir, momentum_score, 0.25),
                (smc_dir, smc_score, 0.10),
            ]
            for direction, score, weight in weighted_directions:
                if direction in direction_scores:
                    direction_scores[direction] += score * weight

            if bullish_count / total >= 0.5:
                final_direction = "BUY"
            elif bearish_count / total >= 0.5:
                final_direction = "SELL"
            elif direction_scores["BULLISH"] >= direction_scores["BEARISH"]:
                final_direction = "BUY"
            else:
                final_direction = "SELL"

            # ---- Hitung Confidence Score (pre-AI) ----
            weights = {
                "trend_h1": 0.25,
                "trend_m15": 0.20,
                "momentum": 0.20,
                "smc": 0.25,
                "volume": 0.10
            }

            weighted_score = (
                trend_score_h1 * weights["trend_h1"] +
                trend_score_m15 * weights["trend_m15"] +
                momentum_score * weights["momentum"] +
                smc_score * weights["smc"] +
                volume_score * weights["volume"]
            )

            # ---- Entry Price dan SL/TP ----
            current_price = df_m5['Close'].iloc[-1]
            sl, tp = self.calculate_sl_tp(df_m15, final_direction, current_price, pair)

            if sl == 0 or tp == 0:
                return empty_signal

            # Verifikasi RR
            sl_distance = abs(current_price - sl)
            tp_distance = abs(current_price - tp)

            if sl_distance == 0:
                return empty_signal

            rr = tp_distance / sl_distance

            if rr < (MIN_RISK_REWARD - 0.05):  # toleransi floating point
                return SignalResult(
                    pair=pair, signal_type="NONE",
                    entry_price=current_price,
                    stop_loss=0, take_profit=0,
                    confidence_score=0,
                    reason=f"RR {rr:.2f} < minimum {MIN_RISK_REWARD}"
                )

            # ---- Build Reason String ----
            bos_found, bos_dir, _ = self.smc.detect_bos(df_m15)
            choch_found, choch_dir, _ = self.smc.detect_choch(df_m15)
            liq_found, liq_dir, _ = self.smc.detect_liquidity_grab(df_m15)

            reasons = []
            if bos_found:
                reasons.append(f"BOS {bos_dir}")
            if choch_found:
                reasons.append(f"ChoCH {choch_dir}")
            if liq_found:
                reasons.append(f"Liquidity Grab")
            reasons.append(f"H1 Trend: {trend_dir_h1}")
            reasons.append(f"M15 Trend: {trend_dir_m15}")
            reasons.append(f"RSI/MACD OK")
            reasons.append(f"RR: {rr:.2f}")

            return SignalResult(
                pair=pair,
                signal_type=final_direction,
                entry_price=current_price,
                stop_loss=sl,
                take_profit=tp,
                confidence_score=round(weighted_score, 2),
                trend_score=trend_score_m15,
                momentum_score=momentum_score,
                smc_score=smc_score,
                volume_score=volume_score,
                risk_reward=round(rr, 2),
                reason=" | ".join(reasons),
                timeframe="M15",
                details={
                    "trend_h1": trend_dir_h1,
                    "trend_m15": trend_dir_m15,
                    "trend_m5": trend_dir_m5,
                    "adx": self.ta.adx(df_m15['High'], df_m15['Low'], df_m15['Close']).iloc[-1],
                    "rsi": self.ta.rsi(df_m15['Close']).iloc[-1],
                    "bos": bos_found,
                    "choch": choch_found,
                    "liquidity_grab": liq_found
                }
            )

        except Exception as e:
            logger.error(f"❌ Error generate signal {pair}: {e}")
            return empty_signal


# Singleton
signal_generator = SignalGenerator()
