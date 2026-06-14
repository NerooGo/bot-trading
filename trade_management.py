"""
trade_management.py - Advanced Trade Management
TP = 2x SL | Break Even @ 1R | Trailing Stop @ 1.5R
"""
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class TradeState:
    ticket: int
    symbol: str
    signal_type: str        # "BUY" or "SELL"
    entry_price: float
    sl: float
    tp: float
    current_price: float
    be_activated: bool = False
    trailing_active: bool = False

    @property
    def risk_distance(self) -> float:
        return abs(self.entry_price - self.sl)

    @property
    def current_r(self) -> float:
        """Berapa R saat ini (1R = 1x risk_distance)"""
        if self.risk_distance == 0:
            return 0
        if self.signal_type == "BUY":
            return (self.current_price - self.entry_price) / self.risk_distance
        else:
            return (self.entry_price - self.current_price) / self.risk_distance


class TradeManager:
    """
    Aturan manajemen trade:
    - TP  = entry ± 2 × SL_distance    (RR 1:2)
    - BE  aktif saat profit >= 1R       → geser SL ke entry
    - TS  aktif saat profit >= 1.5R     → trailing stop 0.5R di belakang harga
    """

    BE_TRIGGER_R  = 1.0    # 1R = break even
    TS_TRIGGER_R  = 1.5    # 1.5R = aktifkan trailing
    TS_TRAIL_R    = 0.5    # Trailing jarak 0.5R dari harga

    def calculate_tp(self, entry: float, sl: float, signal_type: str, rr: float = 2.0) -> float:
        """Hitung TP berdasarkan RR ratio"""
        risk = abs(entry - sl)
        if signal_type == "BUY":
            return round(entry + risk * rr, 5)
        else:
            return round(entry - risk * rr, 5)

    def update_trade(self, state: TradeState) -> Tuple[Optional[float], str]:
        """
        Kembalikan (new_sl, action_description) atau (None, "no_action").
        new_sl = None berarti tidak perlu update.
        """
        r = state.current_r
        action_log = []

        new_sl = None

        # Break Even @ 1R
        if not state.be_activated and r >= self.BE_TRIGGER_R:
            # Geser ke entry (+ sedikit buffer 1 pip jika BUY)
            new_sl = state.entry_price
            state.be_activated = True
            action_log.append(f"🔒 Break Even aktif @ {new_sl:.5f} (profit {r:.1f}R)")

        # Trailing Stop @ 1.5R
        if r >= self.TS_TRIGGER_R:
            trail_distance = state.risk_distance * self.TS_TRAIL_R
            if state.signal_type == "BUY":
                candidate_sl = state.current_price - trail_distance
                if new_sl is None or candidate_sl > (state.sl if new_sl is None else new_sl):
                    new_sl = candidate_sl
                    state.trailing_active = True
                    action_log.append(f"📈 Trailing Stop @ {new_sl:.5f} (profit {r:.1f}R)")
            else:
                candidate_sl = state.current_price + trail_distance
                if new_sl is None or candidate_sl < (state.sl if new_sl is None else new_sl):
                    new_sl = candidate_sl
                    state.trailing_active = True
                    action_log.append(f"📉 Trailing Stop @ {new_sl:.5f} (profit {r:.1f}R)")

        description = " | ".join(action_log) if action_log else "Posisi dalam pemantauan"
        return new_sl, description

    def get_position_status(self, state: TradeState) -> str:
        r = state.current_r
        status = f"R={r:.2f}"
        if state.trailing_active:
            status += " [Trailing ON]"
        elif state.be_activated:
            status += " [BE ON]"
        return status


# Singleton
trade_manager = TradeManager()
