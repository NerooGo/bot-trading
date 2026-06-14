"""
trade_executor.py - Mesin Eksekusi Trading
Menangani seluruh siklus trading dari sinyal hingga eksekusi
"""
import logging
from datetime import datetime
from typing import Dict, Optional, Tuple

from config import MIN_CONFIDENCE, TRADING_PAIRS, AI_PROBABILITY_FILTER_ENABLED
from signal_generator import SignalResult

logger = logging.getLogger(__name__)


class TradeExecutor:
    """Eksekutor trade utama"""

    def __init__(self, mt5_connector, risk_manager, ai_manager, db_manager):
        self.mt5 = mt5_connector
        self.risk_manager = risk_manager
        self.ai = ai_manager
        self.db = db_manager

    def process_signal(
        self,
        signal: SignalResult,
        df_m15,
        df_h1
    ) -> Optional[Dict]:
        """
        Proses sinyal trading lengkap
        1. Validasi sinyal
        2. AI filtering
        3. Risk management check
        4. Eksekusi
        5. Simpan ke database
        6. Simpan hasil
        """
        if signal.signal_type == "NONE":
            return None

        pair = signal.pair
        logger.info(f"🔍 Memproses sinyal {signal.signal_type} {pair} | Pre-AI Score: {signal.confidence_score:.1f}%")

        # ---- Step 1: AI Filter ----
        ai_confidence, recommendation = self.ai.predict_signal(signal, df_m15, df_h1)

        logger.info(f"🤖 AI Score: {ai_confidence:.1f}% | Rekomendasi: {recommendation}")

        if AI_PROBABILITY_FILTER_ENABLED and ai_confidence < MIN_CONFIDENCE:
            logger.info(f"⏭️ Skip {pair}: AI confidence {ai_confidence:.1f}% < {MIN_CONFIDENCE}%")
            # Simpan sinyal yang di-skip
            self._save_skipped_signal(signal, ai_confidence, f"AI confidence rendah: {ai_confidence:.1f}%")
            return None

        if AI_PROBABILITY_FILTER_ENABLED and recommendation == "SKIP":
            logger.info(f"⏭️ Skip {pair}: AI rekomendasi SKIP")
            return None

        if not AI_PROBABILITY_FILTER_ENABLED and ai_confidence < MIN_CONFIDENCE:
            logger.info(
                f"ℹ️ AI confidence {ai_confidence:.1f}% < {MIN_CONFIDENCE}%, "
                "tetap lanjut karena AI hard filter nonaktif"
            )

        # ---- Step 2: Validasi Risk ----
        open_positions = self.mt5.get_open_positions()
        can_open, reason = self.risk_manager.can_open_position(pair, open_positions)

        if not can_open:
            logger.info(f"⏭️ Skip {pair}: {reason}")
            return None

        # ---- Step 3: Cek Spread ----
        if not self.mt5.check_spread(pair):
            logger.info(f"⏭️ Skip {pair}: Spread terlalu tinggi")
            return None

        # ---- Step 4: Hitung Lot ----
        account = self.mt5.get_account_info()
        balance = account.get('balance', 0)
        symbol_info = self.mt5.get_symbol_info(pair)

        if symbol_info is None or balance <= 0:
            logger.error(f"❌ Gagal mendapatkan info simbol atau balance untuk {pair}")
            return None

        lot = self.risk_manager.calculate_lot_size(
            pair=pair,
            balance=balance,
            sl_price=signal.stop_loss,
            entry_price=signal.entry_price,
            symbol_info=symbol_info
        )

        if lot <= 0:
            logger.error(f"❌ Kalkulasi lot gagal untuk {pair}")
            return None

        # ---- Step 5: Eksekusi Order ----
        comment = f"AI_BOT|{ai_confidence:.0f}%|{signal.signal_type}"

        order_result = self.mt5.place_order(
            symbol=pair,
            order_type=signal.signal_type,
            lot=lot,
            price=signal.entry_price,
            sl=signal.stop_loss,
            tp=signal.take_profit,
            comment=comment
        )

        if order_result is None:
            logger.error(f"❌ Eksekusi order {pair} gagal")
            return None

        ticket = order_result['ticket']
        exec_price = order_result.get('price', signal.entry_price)

        logger.info(
            f"✅ Trade berhasil! #{ticket} {signal.signal_type} {pair} "
            f"Lot:{lot} @ {exec_price} | SL:{signal.stop_loss} | TP:{signal.take_profit} "
            f"| AI:{ai_confidence:.1f}%"
        )

        # ---- Step 6: Simpan ke Database ----
        trade_data = {
            "ticket": ticket,
            "pair": pair,
            "trade_type": signal.signal_type,
            "entry_price": exec_price,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
            "lot_size": lot,
            "confidence_score": ai_confidence,
            "entry_reason": signal.reason,
            "status": "OPEN",
            "timeframe": signal.timeframe,
            "open_time": datetime.utcnow()
        }
        self.db.save_trade(trade_data)

        # ---- Step 7: Simpan Sinyal ----
        signal_data = {
            "pair": pair,
            "signal_type": signal.signal_type,
            "entry_price": exec_price,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
            "confidence_score": ai_confidence,
            "trend_score": signal.trend_score,
            "momentum_score": signal.momentum_score,
            "smc_score": signal.smc_score,
            "volume_score": signal.volume_score,
            "reason": signal.reason,
            "executed": True,
            "timeframe": signal.timeframe
        }
        self.db.save_signal(signal_data)

        # ---- Step 8: Notifikasi dinonaktifkan ----
        try:
            rr = signal.risk_reward
            logger.debug(f"Notifikasi entry dinonaktifkan. RR={rr}")
        except Exception as e:
            logger.debug(f"Notifikasi dinonaktifkan: {e}")

        return order_result

    def check_and_close_positions(self):
        """Cek dan tutup posisi yang perlu ditutup"""
        open_positions = self.mt5.get_open_positions()

        for position in open_positions:
            ticket = position['ticket']
            symbol = position['symbol']
            profit = position['profit']
            current_price = position['current_price']
            entry_price = position['open_price']
            tp = position['tp']
            sl = position['sl']
            pos_type = position['type']

            # Cek apakah TP/SL sudah tercapai (untuk simulasi)
            if pos_type == "BUY":
                if tp > 0 and current_price >= tp:
                    self._close_trade(ticket, symbol, current_price, "TP_HIT")
                elif sl > 0 and current_price <= sl:
                    self._close_trade(ticket, symbol, current_price, "SL_HIT")
            elif pos_type == "SELL":
                if tp > 0 and current_price <= tp:
                    self._close_trade(ticket, symbol, current_price, "TP_HIT")
                elif sl > 0 and current_price >= sl:
                    self._close_trade(ticket, symbol, current_price, "SL_HIT")

    def _close_trade(self, ticket: int, symbol: str, exit_price: float, close_reason: str):
        """Tutup trade dan update database"""
        trade = self.db.get_trade_by_ticket(ticket)
        if trade is None:
            return

        # Hitung profit (simplified)
        if trade.trade_type == "BUY":
            pips = (exit_price - trade.entry_price) / 0.0001
        else:
            pips = (trade.entry_price - exit_price) / 0.0001

        profit = pips * trade.lot_size * 1.0  # Simplified calculation

        # Update database
        self.db.close_trade(ticket, exit_price, profit, pips)

        # Update risk manager
        self.risk_manager.record_trade_result(profit)

        logger.info(f"📊 Trade #{ticket} {symbol} ditutup: {close_reason} | Profit: {profit:.2f}")

    def _save_skipped_signal(self, signal: SignalResult, ai_confidence: float, reason: str):
        """Simpan sinyal yang di-skip"""
        try:
            signal_data = {
                "pair": signal.pair,
                "signal_type": signal.signal_type,
                "entry_price": signal.entry_price,
                "stop_loss": signal.stop_loss,
                "take_profit": signal.take_profit,
                "confidence_score": ai_confidence,
                "trend_score": signal.trend_score,
                "momentum_score": signal.momentum_score,
                "smc_score": signal.smc_score,
                "volume_score": signal.volume_score,
                "reason": f"SKIP: {reason}",
                "executed": False,
                "timeframe": signal.timeframe
            }
            self.db.save_signal(signal_data)
        except Exception as e:
            logger.error(f"❌ Gagal simpan skipped signal: {e}")
