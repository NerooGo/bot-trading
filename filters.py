"""
filters.py - Advanced Filter Module
Session Filter, News Filter, Volatility Filter, Entry Quality Filter
"""
import logging
from datetime import datetime, time, timezone
from typing import Tuple, Dict, Optional
import pytz

from config import (
    ALLOW_ASIAN_SESSION,
    ATR_MIN_RATIO,
    MIN_BODY_RATIO as CONFIG_MIN_BODY_RATIO,
    MIN_CANDLE_RANGE_ATR_RATIO as CONFIG_MIN_CANDLE_RANGE_ATR_RATIO,
)

logger = logging.getLogger(__name__)


class SessionFilter:
    """
    Filter sesi trading:
    - London:       08:00 - 17:00 UTC
    - New York:     13:00 - 22:00 UTC
    - Overlap:      13:00 - 17:00 UTC  <- Sesi terbaik
    Hindari: Asian (00:00-08:00) & Rollover (21:55-22:05)
    """

    SESSIONS = {
        "london":   (time(7, 0),  time(16, 0)),
        "new_york": (time(12, 0), time(21, 0)),
        "overlap":  (time(12, 0), time(16, 0)),
    }
    ROLLOVER_START = time(21, 50)
    ROLLOVER_END   = time(22, 10)
    ASIAN_END      = time(7, 0)

    @staticmethod
    def get_utc_now() -> datetime:
        return datetime.now(timezone.utc)

    def is_trading_allowed(self) -> Tuple[bool, str]:
        now_utc = self.get_utc_now().time().replace(tzinfo=None)

        # Blok rollover
        if self.ROLLOVER_START <= now_utc or now_utc <= time(0, 10):
            pass  # check lebih lanjut
        if self.ROLLOVER_START <= now_utc <= self.ROLLOVER_END:
            return False, "Market rollover – skip"

        # Blok Asian session murni
        if now_utc < self.ASIAN_END and not ALLOW_ASIAN_SESSION:
            return False, f"Asian session ({now_utc.strftime('%H:%M')} UTC) – skip"

        # Cek sesi aktif
        in_london   = self.SESSIONS["london"][0]   <= now_utc <= self.SESSIONS["london"][1]
        in_new_york = self.SESSIONS["new_york"][0] <= now_utc <= self.SESSIONS["new_york"][1]

        if not (in_london or in_new_york):
            if ALLOW_ASIAN_SESSION:
                return True, f"Off-session scalp aktif ({now_utc.strftime('%H:%M')} UTC)"
            return False, f"Di luar sesi aktif ({now_utc.strftime('%H:%M')} UTC)"

        in_overlap = self.SESSIONS["overlap"][0] <= now_utc <= self.SESSIONS["overlap"][1]
        session_name = "London-NY Overlap" if in_overlap else ("London" if in_london else "New York")
        return True, f"Sesi aktif: {session_name}"


class NewsFilter:
    """
    Filter berita merah (high-impact).
    Tanpa API eksternal: gunakan daftar waktu berita manual dari .env/config
    atau integrate dengan ForexFactory RSS feed.
    Default: block 30 menit sebelum/sesudah berita merah.
    """

    BLOCK_MINUTES_BEFORE = 30
    BLOCK_MINUTES_AFTER  = 30

    # Format: list of datetime strings "YYYY-MM-DD HH:MM" UTC
    # Diisi manual atau dari fetch otomatis
    _news_events: list = []

    @classmethod
    def set_news_events(cls, events: list):
        """Set daftar waktu berita merah (datetime UTC)"""
        cls._news_events = events

    def is_news_safe(self) -> Tuple[bool, str]:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for event_time in self._news_events:
            if isinstance(event_time, str):
                try:
                    event_time = datetime.strptime(event_time, "%Y-%m-%d %H:%M")
                except Exception:
                    continue
            delta_minutes = (event_time - now).total_seconds() / 60
            if -self.BLOCK_MINUTES_AFTER <= delta_minutes <= self.BLOCK_MINUTES_BEFORE:
                if delta_minutes > 0:
                    return False, f"Berita merah dalam {delta_minutes:.0f} menit"
                else:
                    return False, f"Berita merah {abs(delta_minutes):.0f} menit lalu – masih block"
        return True, "Aman dari berita merah"


class VolatilityFilter:
    """
    Filter volatilitas menggunakan ATR(14).
    Entry hanya jika ATR saat ini >= rata-rata ATR 20 candle terakhir.
    """

    def is_volatility_sufficient(self, atr_current: float, atr_series) -> Tuple[bool, str]:
        """
        atr_series: list/array ATR 20 candle terakhir (termasuk current)
        """
        try:
            if atr_series is None or len(atr_series) < 5:
                return True, "ATR data kurang – lolos default"

            atr_avg = sum(atr_series[-20:]) / len(atr_series[-20:])
            ratio = atr_current / atr_avg if atr_avg > 0 else 1.0

            if atr_current < atr_avg * ATR_MIN_RATIO:
                return False, f"ATR terlalu rendah ({atr_current:.5f} < avg {atr_avg:.5f}, ratio={ratio:.2f})"
            return True, f"Volatilitas OK (ATR={atr_current:.5f}, avg={atr_avg:.5f}, ratio={ratio:.2f})"
        except Exception as e:
            logger.error(f"VolatilityFilter error: {e}")
            return True, "ATR check error – lolos"


class EntryQualityFilter:
    """
    Tolak entry candle kecil, spread tinggi, dan pasar sideways (ADX < 25).
    """

    MIN_BODY_RATIO = CONFIG_MIN_BODY_RATIO
    MIN_CANDLE_RANGE_ATR_RATIO = CONFIG_MIN_CANDLE_RANGE_ATR_RATIO

    def check_entry_quality(
        self,
        open_: float, high: float, low: float, close: float,
        atr: float, spread: float, max_spread: float,
        adx: float
    ) -> Tuple[bool, str]:
        reasons = []

        # 1. Cek spread
        if spread > max_spread:
            return False, f"Spread tinggi ({spread:.1f} > max {max_spread:.1f})"

        # 2. Cek ADX (sideways)
        from config import ADX_MIN_TREND
        if adx < ADX_MIN_TREND:
            return False, f"Market sideways (ADX={adx:.1f} < {ADX_MIN_TREND})"

        # 3. Cek ukuran candle
        candle_range = high - low
        if atr > 0 and candle_range < atr * self.MIN_CANDLE_RANGE_ATR_RATIO:
            return False, f"Candle terlalu kecil (range={candle_range:.5f} < {atr*self.MIN_CANDLE_RANGE_ATR_RATIO:.5f})"

        # 4. Cek body ratio
        body = abs(close - open_)
        if candle_range > 0:
            body_ratio = body / candle_range
            if body_ratio < self.MIN_BODY_RATIO:
                reasons.append(f"Body kecil (ratio={body_ratio:.2f})")

        if reasons:
            return False, " | ".join(reasons)

        return True, f"Kualitas entry OK (ADX={adx:.1f}, spread={spread:.1f})"


# Singleton instances
session_filter    = SessionFilter()
news_filter       = NewsFilter()
volatility_filter = VolatilityFilter()
entry_quality_filter = EntryQualityFilter()
