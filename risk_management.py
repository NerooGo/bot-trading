"""
risk_management.py - Modul Manajemen Risiko
Mengelola lot sizing, SL/TP, trailing stop, break even
"""
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

from config import (
    RISK_PER_TRADE, MAX_POSITIONS_PER_PAIR, MAX_TOTAL_POSITIONS,
    MIN_RISK_REWARD, TRAILING_STOP_ACTIVATION, BREAKEVEN_ACTIVATION,
    SYMBOL_DIGITS, TRADING_PAIRS
)

logger = logging.getLogger(__name__)


class RiskManager:
    """Manajer risiko utama"""

    def __init__(self):
        self.initial_balance = None
        self.current_risk_multiplier = 1.0
        self.consecutive_losses = 0
        self.daily_trade_count = 0
        self.daily_profit = 0.0
        self._last_reset_date = datetime.now().date()

    def _reset_daily_stats_if_needed(self):
        """Reset statistik harian jika hari baru"""
        today = datetime.now().date()
        if today != self._last_reset_date:
            self.daily_trade_count = 0
            self.daily_profit = 0.0
            self._last_reset_date = today

    def calculate_lot_size(
        self,
        pair: str,
        balance: float,
        sl_price: float,
        entry_price: float,
        symbol_info: Dict
    ) -> float:
        """
        Hitung lot size berdasarkan risk management
        Risk = 1% dari balance
        """
        try:
            if balance <= 0 or sl_price <= 0:
                return symbol_info.get('min_lot', 0.01)

            # Risk amount dalam mata uang akun
            risk_amount = balance * RISK_PER_TRADE * self.current_risk_multiplier

            # Jarak SL dalam price
            sl_distance = abs(entry_price - sl_price)
            if sl_distance == 0:
                return symbol_info.get('min_lot', 0.01)

            # Kalkulasi lot berdasarkan pair
            contract_size = symbol_info.get('contract_size', 100000)
            digits = SYMBOL_DIGITS.get(pair, 5)

            if pair == "XAUUSD":
                # Gold: contract_size = 100 oz, pip = 0.01
                pip_value_per_lot = contract_size * 0.01
                sl_pips = sl_distance / 0.01
            elif "JPY" in pair:
                # JPY pairs: pip = 0.01
                pip_value_per_lot = contract_size * 0.01 / entry_price
                sl_pips = sl_distance / 0.01
            else:
                # Standard pairs: pip = 0.0001
                pip_value_per_lot = contract_size * 0.0001
                sl_pips = sl_distance / 0.0001

            # Lot size
            if pip_value_per_lot > 0 and sl_pips > 0:
                lot = risk_amount / (sl_pips * pip_value_per_lot)
            else:
                lot = symbol_info.get('min_lot', 0.01)

            # Round ke step lot
            lot_step = symbol_info.get('lot_step', 0.01)
            lot = max(lot_step, round(lot / lot_step) * lot_step)

            # Batasi lot
            min_lot = symbol_info.get('min_lot', 0.01)
            max_lot = min(symbol_info.get('max_lot', 100.0), 5.0)  # Max 5 lot
            lot = max(min_lot, min(lot, max_lot))

            logger.info(
                f"📊 Lot kalkulasi {pair}: "
                f"Balance={balance:.2f}, Risk={risk_amount:.2f}, "
                f"SL_dist={sl_distance:.5f}, Lot={lot:.2f}"
            )

            return lot

        except Exception as e:
            logger.error(f"❌ Error kalkulasi lot {pair}: {e}")
            return 0.01

    def can_open_position(
        self,
        pair: str,
        open_positions: List[Dict]
    ) -> Tuple[bool, str]:
        """
        Cek apakah boleh membuka posisi baru
        Returns: (can_open, reason)
        """
        # Cek total posisi
        total_positions = len(open_positions)
        if total_positions >= MAX_TOTAL_POSITIONS:
            return False, f"Maksimal {MAX_TOTAL_POSITIONS} posisi terbuka"

        # Cek posisi per pair
        pair_positions = [p for p in open_positions if p.get('symbol') == pair]
        if len(pair_positions) >= MAX_POSITIONS_PER_PAIR:
            return False, f"Sudah ada posisi untuk {pair}"

        # Cek consecutive losses - reduce risk
        if self.consecutive_losses >= 3:
            logger.warning(f"⚠️ {self.consecutive_losses} kekalahan berturut-turut, lot dikurangi")

        return True, "OK"

    def update_risk_multiplier(self, recent_winrate: float):
        """
        Update multiplier lot berdasarkan winrate
        Jika winrate turun, lot otomatis dikurangi
        """
        if recent_winrate >= 0.65:
            self.current_risk_multiplier = 1.0
        elif recent_winrate >= 0.55:
            self.current_risk_multiplier = 0.8
        elif recent_winrate >= 0.45:
            self.current_risk_multiplier = 0.6
        elif recent_winrate >= 0.35:
            self.current_risk_multiplier = 0.4
        else:
            self.current_risk_multiplier = 0.25

        logger.info(f"📊 Risk multiplier: {self.current_risk_multiplier:.2f} (Winrate: {recent_winrate:.1%})")

    def record_trade_result(self, profit: float):
        """Catat hasil trade"""
        self._reset_daily_stats_if_needed()
        self.daily_trade_count += 1
        self.daily_profit += profit

        if profit > 0:
            self.consecutive_losses = 0
        else:
            self.consecutive_losses += 1

    def check_breakeven(
        self,
        position: Dict,
        current_price: float
    ) -> Optional[float]:
        """
        Cek apakah perlu aktivasi break even
        Returns: new_sl jika perlu dimodifikasi, None jika tidak
        """
        try:
            entry = position['open_price']
            tp = position['tp']
            sl = position['sl']
            pos_type = position['type']

            if tp == 0 or sl == 0:
                return None

            # Jarak total TP
            tp_distance = abs(tp - entry)
            if tp_distance == 0:
                return None

            # Progress menuju TP
            if pos_type == "BUY":
                current_progress = (current_price - entry) / tp_distance
                # Break even jika sudah 30% menuju TP
                if current_progress >= BREAKEVEN_ACTIVATION and sl < entry:
                    new_sl = entry + 0.0001  # Sedikit di atas entry
                    digits = 5
                    return round(new_sl, digits)

            elif pos_type == "SELL":
                current_progress = (entry - current_price) / tp_distance
                if current_progress >= BREAKEVEN_ACTIVATION and sl > entry:
                    new_sl = entry - 0.0001
                    digits = 5
                    return round(new_sl, digits)

            return None

        except Exception as e:
            logger.error(f"❌ Error cek break even: {e}")
            return None

    def calculate_trailing_stop(
        self,
        position: Dict,
        current_price: float,
        atr_value: float
    ) -> Optional[float]:
        """
        Kalkulasi trailing stop
        Returns: new_sl jika perlu diupdate, None jika tidak
        """
        try:
            entry = position['open_price']
            tp = position['tp']
            sl = position['sl']
            pos_type = position['type']

            if tp == 0 or sl == 0 or atr_value == 0:
                return None

            tp_distance = abs(tp - entry)
            if tp_distance == 0:
                return None

            # Trailing stop jarak = 1.5x ATR
            trail_distance = atr_value * 1.5

            if pos_type == "BUY":
                progress = (current_price - entry) / tp_distance
                if progress >= TRAILING_STOP_ACTIVATION:
                    new_sl = current_price - trail_distance
                    # Hanya update jika new_sl lebih baik dari sl saat ini
                    if new_sl > sl:
                        digits = 5
                        return round(new_sl, digits)

            elif pos_type == "SELL":
                progress = (entry - current_price) / tp_distance
                if progress >= TRAILING_STOP_ACTIVATION:
                    new_sl = current_price + trail_distance
                    # Hanya update jika new_sl lebih baik
                    if new_sl < sl:
                        digits = 5
                        return round(new_sl, digits)

            return None

        except Exception as e:
            logger.error(f"❌ Error kalkulasi trailing stop: {e}")
            return None

    def calculate_max_drawdown(self, equity_history: List[float]) -> float:
        """Hitung Maximum Drawdown"""
        if len(equity_history) < 2:
            return 0.0

        peak = equity_history[0]
        max_dd = 0.0

        for equity in equity_history:
            if equity > peak:
                peak = equity
            drawdown = (peak - equity) / peak * 100
            max_dd = max(max_dd, drawdown)

        return max_dd

    def get_status(self) -> Dict:
        """Dapatkan status risk management"""
        return {
            "risk_multiplier": self.current_risk_multiplier,
            "consecutive_losses": self.consecutive_losses,
            "daily_trade_count": self.daily_trade_count,
            "daily_profit": self.daily_profit,
            "risk_per_trade_pct": RISK_PER_TRADE * 100 * self.current_risk_multiplier
        }


class PositionMonitor:
    """Monitor dan kelola posisi aktif"""

    def __init__(self, mt5_connector, risk_manager: RiskManager):
        self.mt5 = mt5_connector
        self.risk_manager = risk_manager
        self.monitored_positions: Dict[int, Dict] = {}

    def register_position(self, ticket: int, position_data: Dict):
        """Daftarkan posisi baru untuk monitoring"""
        self.monitored_positions[ticket] = {
            **position_data,
            'breakeven_active': False,
            'trailing_active': False
        }
        logger.info(f"📌 Posisi #{ticket} terdaftar untuk monitoring")

    def update_all_positions(self, atr_values: Dict[str, float] = None):
        """Update semua posisi aktif"""
        if atr_values is None:
            atr_values = {}

        open_positions = self.mt5.get_open_positions()

        for position in open_positions:
            ticket = position['ticket']
            symbol = position['symbol']
            current_price = position['current_price']

            # Ambil ATR untuk pair ini
            atr = atr_values.get(symbol, 0)

            # Cek break even
            be_sl = self.risk_manager.check_breakeven(position, current_price)
            if be_sl is not None:
                if self.mt5.modify_position(ticket, sl=be_sl):
                    logger.info(f"✅ Break Even aktif #{ticket} {symbol} SL→{be_sl}")
                    if ticket in self.monitored_positions:
                        self.monitored_positions[ticket]['breakeven_active'] = True

                    # Update database
                    try:
                        from database import db_manager
                        db_manager.update_trade(ticket, {"breakeven_active": True})
                    except Exception:
                        pass

            # Cek trailing stop (hanya jika ATR tersedia)
            elif atr > 0:
                ts_sl = self.risk_manager.calculate_trailing_stop(position, current_price, atr)
                if ts_sl is not None:
                    if self.mt5.modify_position(ticket, sl=ts_sl):
                        logger.info(f"✅ Trailing Stop update #{ticket} {symbol} SL→{ts_sl}")
                        if ticket in self.monitored_positions:
                            self.monitored_positions[ticket]['trailing_active'] = True

                        try:
                            from database import db_manager
                            db_manager.update_trade(ticket, {"trailing_stop_active": True})
                        except Exception:
                            pass

    def remove_position(self, ticket: int):
        """Hapus posisi dari monitoring"""
        if ticket in self.monitored_positions:
            del self.monitored_positions[ticket]


# Singleton
risk_manager = RiskManager()
