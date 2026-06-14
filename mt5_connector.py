"""
mt5_connector.py - Koneksi dan Interaksi dengan MetaTrader 5
Menangani semua komunikasi dengan platform MT5
"""
import logging
import time
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

import pandas as pd
import numpy as np

from config import (
    MT5_LOGIN, MT5_PASSWORD, MT5_SERVER,
    TRADING_PAIRS, SYMBOL_DIGITS, MAX_SPREAD_PIPS
)

logger = logging.getLogger(__name__)

# Import MT5 dengan penanganan error
try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
    logger.info("✅ MetaTrader5 library berhasil diimport")
except ImportError:
    MT5_AVAILABLE = False
    logger.warning("⚠️ MetaTrader5 tidak tersedia - Mode Simulasi Aktif")

# Mapping timeframe string ke MT5 constant
TIMEFRAME_MAP = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 60,
    "H4": 240,
    "D1": 1440,
    "W1": 10080,
    "MN1": 43200,
}


class MT5Connector:
    """Kelas untuk mengelola koneksi MetaTrader 5"""

    def __init__(self):
        self.connected = False
        self.account_info = {}
        self._last_reconnect = 0
        self._reconnect_interval = 30  # detik

    def connect(self) -> bool:
        """Buat koneksi ke MT5"""
        if not MT5_AVAILABLE:
            logger.warning("⚠️ MT5 tidak tersedia - menggunakan mode simulasi")
            self.connected = True  # Simulasi mode
            return True

        try:
            # Inisialisasi MT5
            if not mt5.initialize():
                logger.error(f"❌ MT5 initialize gagal: {mt5.last_error()}")
                return False

            # Login ke akun
            if MT5_LOGIN and MT5_PASSWORD and MT5_SERVER:
                authorized = mt5.login(
                    login=MT5_LOGIN,
                    password=MT5_PASSWORD,
                    server=MT5_SERVER
                )
                if not authorized:
                    logger.error(f"❌ Login MT5 gagal: {mt5.last_error()}")
                    mt5.shutdown()
                    return False

            # Verifikasi koneksi
            account = mt5.account_info()
            if account is None:
                logger.error("❌ Gagal mendapatkan info akun MT5")
                return False

            self.connected = True
            self.account_info = {
                "login": account.login,
                "server": account.server,
                "name": account.name,
                "balance": account.balance,
                "currency": account.currency,
                "leverage": account.leverage
            }

            logger.info(f"✅ Terhubung ke MT5 - Akun: {account.login} | Server: {account.server}")
            logger.info(f"💰 Balance: {account.balance} {account.currency} | Leverage: 1:{account.leverage}")

            # Aktifkan semua pair yang digunakan
            for symbol in TRADING_PAIRS:
                mt5.symbol_select(symbol, True)
                logger.info(f"📊 Pair aktif: {symbol}")

            return True

        except Exception as e:
            logger.error(f"❌ Error koneksi MT5: {e}")
            return False

    def disconnect(self):
        """Putuskan koneksi MT5"""
        if MT5_AVAILABLE and self.connected:
            mt5.shutdown()
            self.connected = False
            logger.info("🔌 Koneksi MT5 diputus")

    def reconnect(self) -> bool:
        """Reconnect ke MT5 jika koneksi terputus"""
        current_time = time.time()
        if current_time - self._last_reconnect < self._reconnect_interval:
            return False

        self._last_reconnect = current_time
        logger.warning("🔄 Mencoba reconnect ke MT5...")
        self.disconnect()
        time.sleep(2)
        return self.connect()

    def is_connected(self) -> bool:
        """Cek status koneksi"""
        if not MT5_AVAILABLE:
            return True  # Simulasi

        if not self.connected:
            return False

        try:
            terminal_info = mt5.terminal_info()
            if terminal_info is None:
                self.connected = False
                return False
            return terminal_info.connected
        except Exception:
            self.connected = False
            return False

    # ==================== ACCOUNT INFO ====================

    def get_account_info(self) -> Dict[str, Any]:
        """Dapatkan informasi akun"""
        if not MT5_AVAILABLE:
            return self._get_simulated_account()

        try:
            account = mt5.account_info()
            if account is None:
                logger.error(f"❌ Gagal mendapatkan info akun: {mt5.last_error()}")
                return {}

            return {
                "login": account.login,
                "balance": account.balance,
                "equity": account.equity,
                "margin": account.margin,
                "free_margin": account.margin_free,
                "margin_level": account.margin_level,
                "profit": account.profit,
                "currency": account.currency,
                "leverage": account.leverage,
                "server": account.server,
                "company": account.company
            }
        except Exception as e:
            logger.error(f"❌ Error mendapatkan info akun: {e}")
            return {}

    def _get_simulated_account(self) -> Dict[str, Any]:
        """Data akun simulasi untuk testing"""
        return {
            "login": 12345678,
            "balance": 10000.0,
            "equity": 10050.0,
            "margin": 200.0,
            "free_margin": 9850.0,
            "margin_level": 5025.0,
            "profit": 50.0,
            "currency": "USD",
            "leverage": 500,
            "server": "Demo-Server",
            "company": "AI Trading Bot Demo"
        }

    # ==================== MARKET DATA ====================

    def get_candles(self, symbol: str, timeframe: str, count: int = 500) -> Optional[pd.DataFrame]:
        """Ambil data candlestick"""
        if not MT5_AVAILABLE:
            return self._generate_simulated_candles(symbol, timeframe, count)

        try:
            tf_value = TIMEFRAME_MAP.get(timeframe)
            if tf_value is None:
                logger.error(f"❌ Timeframe tidak valid: {timeframe}")
                return None

            # Konversi ke MT5 timeframe constant
            mt5_tf = getattr(mt5, f"TIMEFRAME_{timeframe}", None)
            if mt5_tf is None:
                # Fallback ke mapping manual
                tf_map = {
                    "M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5,
                    "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30,
                    "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4,
                    "D1": mt5.TIMEFRAME_D1
                }
                mt5_tf = tf_map.get(timeframe, mt5.TIMEFRAME_M5)

            rates = mt5.copy_rates_from_pos(symbol, mt5_tf, 0, count)
            if rates is None or len(rates) == 0:
                logger.warning(f"⚠️ Tidak ada data untuk {symbol} {timeframe}")
                return None

            df = pd.DataFrame(rates)
            df['time'] = pd.to_datetime(df['time'], unit='s')
            df.set_index('time', inplace=True)
            df.rename(columns={
                'open': 'Open', 'high': 'High',
                'low': 'Low', 'close': 'Close',
                'tick_volume': 'Volume'
            }, inplace=True)

            return df

        except Exception as e:
            logger.error(f"❌ Error mendapatkan candles {symbol} {timeframe}: {e}")
            return None

    def _generate_simulated_candles(self, symbol: str, timeframe: str, count: int) -> pd.DataFrame:
        """Generate data candle simulasi untuk testing"""
        np.random.seed(42)

        # Base price per pair
        base_prices = {
            "XAUUSD": 3350.0, "EURUSD": 1.0850,
            "GBPUSD": 1.2650, "USDJPY": 150.50
        }
        base_price = base_prices.get(symbol, 1.0)
        volatility = base_price * 0.001

        dates = pd.date_range(end=datetime.now(), periods=count, freq='5min')
        prices = [base_price]

        for _ in range(count - 1):
            change = np.random.normal(0, volatility)
            prices.append(prices[-1] + change)

        df = pd.DataFrame(index=dates)
        df['Open'] = prices
        df['High'] = df['Open'] + abs(np.random.normal(0, volatility * 0.5, count))
        df['Low'] = df['Open'] - abs(np.random.normal(0, volatility * 0.5, count))
        df['Close'] = df['Open'] + np.random.normal(0, volatility * 0.3, count)
        df['Volume'] = np.random.randint(100, 1000, count).astype(float)

        # Pastikan High >= max(Open, Close) dan Low <= min(Open, Close)
        df['High'] = df[['High', 'Open', 'Close']].max(axis=1)
        df['Low'] = df[['Low', 'Open', 'Close']].min(axis=1)

        return df

    def get_current_price(self, symbol: str) -> Optional[Dict[str, float]]:
        """Dapatkan harga terkini"""
        if not MT5_AVAILABLE:
            base_prices = {
                "XAUUSD": 3350.0, "EURUSD": 1.0850,
                "GBPUSD": 1.2650, "USDJPY": 150.50
            }
            price = base_prices.get(symbol, 1.0)
            return {"bid": price, "ask": price + 0.0001, "spread": 0.0001}

        try:
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return None

            return {
                "bid": tick.bid,
                "ask": tick.ask,
                "spread": tick.ask - tick.bid,
                "time": datetime.fromtimestamp(tick.time)
            }
        except Exception as e:
            logger.error(f"❌ Error mendapatkan harga {symbol}: {e}")
            return None

    def get_current_spread(self, symbol: str) -> float:
        """Dapatkan spread saat ini dalam pips."""
        price = self.get_current_price(symbol)
        if price is None:
            return 0.0

        digits = SYMBOL_DIGITS.get(symbol, 5)
        pip_size = 0.01 if digits in (2, 3) else 0.0001
        return price["spread"] / pip_size if pip_size > 0 else 0.0

    def get_symbol_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Dapatkan informasi simbol"""
        if not MT5_AVAILABLE:
            digits = SYMBOL_DIGITS.get(symbol, 5)
            return {
                "digits": digits,
                "point": 10 ** (-digits),
                "contract_size": 100000 if symbol != "XAUUSD" else 100,
                "tick_value": 1.0,
                "min_lot": 0.01,
                "max_lot": 100.0,
                "lot_step": 0.01
            }

        try:
            info = mt5.symbol_info(symbol)
            if info is None:
                return None

            return {
                "digits": info.digits,
                "point": info.point,
                "contract_size": info.trade_contract_size,
                "tick_value": info.trade_tick_value,
                "min_lot": info.volume_min,
                "max_lot": info.volume_max,
                "lot_step": info.volume_step,
                "spread": info.spread
            }
        except Exception as e:
            logger.error(f"❌ Error mendapatkan info simbol {symbol}: {e}")
            return None

    def _get_filling_mode_candidates(self, symbol: str) -> List[Tuple[str, int]]:
        """Susun daftar filling mode yang paling mungkin didukung broker."""
        if not MT5_AVAILABLE:
            return []

        modes = [
            ("FOK", mt5.ORDER_FILLING_FOK),
            ("IOC", mt5.ORDER_FILLING_IOC),
            ("RETURN", mt5.ORDER_FILLING_RETURN),
        ]

        try:
            info = mt5.symbol_info(symbol)
            filling_mode = getattr(info, "filling_mode", None) if info else None
        except Exception as e:
            logger.warning(f"Tidak bisa membaca filling mode {symbol}: {e}")
            filling_mode = None

        preferred: List[Tuple[str, int]] = []
        if filling_mode is not None:
            filling_flags = [
                ("FOK", mt5.ORDER_FILLING_FOK, getattr(mt5, "SYMBOL_FILLING_FOK", None)),
                ("IOC", mt5.ORDER_FILLING_IOC, getattr(mt5, "SYMBOL_FILLING_IOC", None)),
            ]
            for name, order_mode, symbol_flag in filling_flags:
                if symbol_flag is not None and filling_mode & symbol_flag:
                    preferred.append((name, order_mode))

            if not preferred:
                for name, order_mode in modes:
                    if filling_mode == order_mode:
                        preferred.append((name, order_mode))

        candidates: List[Tuple[str, int]] = []
        seen = set()
        for name, order_mode in preferred + modes:
            if order_mode not in seen:
                candidates.append((name, order_mode))
                seen.add(order_mode)

        return candidates

    def _order_send_with_filling_fallback(
        self,
        request: Dict[str, Any],
        symbol: str,
        action_label: str
    ):
        """Kirim order dan coba filling mode lain jika broker menolak mode awal."""
        invalid_fill_codes = {10030, getattr(mt5, "TRADE_RETCODE_INVALID_FILL", 10030)}
        last_result = None

        for filling_name, filling_mode in self._get_filling_mode_candidates(symbol):
            order_request = request.copy()
            order_request["type_filling"] = filling_mode
            result = mt5.order_send(order_request)
            last_result = result

            if result is None:
                logger.error(f"{action_label} gagal: order_send return None - {mt5.last_error()}")
                continue

            if result.retcode not in invalid_fill_codes:
                if filling_name != "IOC":
                    logger.info(f"{action_label} {symbol} memakai filling mode {filling_name}")
                return result

            logger.warning(
                f"{action_label} {symbol}: filling mode {filling_name} tidak didukung "
                f"({result.retcode} - {result.comment}), mencoba mode lain"
            )

        return last_result

    # ==================== POSITION MANAGEMENT ====================

    def get_open_positions(self, symbol: str = None) -> List[Dict]:
        """Dapatkan posisi terbuka"""
        if not MT5_AVAILABLE:
            return []

        try:
            if symbol:
                positions = mt5.positions_get(symbol=symbol)
            else:
                positions = mt5.positions_get()

            if positions is None:
                return []

            result = []
            for pos in positions:
                result.append({
                    "ticket": pos.ticket,
                    "symbol": pos.symbol,
                    "type": "BUY" if pos.type == 0 else "SELL",
                    "volume": pos.volume,
                    "open_price": pos.price_open,
                    "current_price": pos.price_current,
                    "sl": pos.sl,
                    "tp": pos.tp,
                    "profit": pos.profit,
                    "swap": pos.swap,
                    "open_time": datetime.fromtimestamp(pos.time),
                    "comment": pos.comment
                })
            return result

        except Exception as e:
            logger.error(f"❌ Error mendapatkan posisi: {e}")
            return []

    def count_open_positions(self, symbol: str = None) -> int:
        """Hitung jumlah posisi terbuka"""
        return len(self.get_open_positions(symbol))

    # ==================== ORDER EXECUTION ====================

    def place_order(
        self,
        symbol: str,
        order_type: str,
        lot: float,
        price: float,
        sl: float,
        tp: float,
        comment: str = "AI Trading Bot"
    ) -> Optional[Dict]:
        """Eksekusi order trading"""
        if not MT5_AVAILABLE:
            # Simulasi eksekusi
            import random
            ticket = random.randint(10000000, 99999999)
            logger.info(f"📊 [SIMULASI] Order: {order_type} {symbol} Lot:{lot} @ {price} SL:{sl} TP:{tp}")
            return {
                "ticket": ticket,
                "symbol": symbol,
                "type": order_type,
                "volume": lot,
                "price": price,
                "sl": sl,
                "tp": tp,
                "comment": comment,
                "retcode": 10009
            }

        try:
            # Dapatkan harga terkini
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                logger.error(f"❌ Tidak bisa mendapatkan harga {symbol}")
                return None

            # Tentukan tipe order
            if order_type.upper() == "BUY":
                mt5_type = mt5.ORDER_TYPE_BUY
                exec_price = tick.ask
            elif order_type.upper() == "SELL":
                mt5_type = mt5.ORDER_TYPE_SELL
                exec_price = tick.bid
            else:
                logger.error(f"❌ Tipe order tidak valid: {order_type}")
                return None

            # Buat request order
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": lot,
                "type": mt5_type,
                "price": exec_price,
                "sl": sl,
                "tp": tp,
                "deviation": 10,
                "magic": 202401,
                "comment": comment,
                "type_time": mt5.ORDER_TIME_GTC,
            }

            # Kirim order
            result = self._order_send_with_filling_fallback(request, symbol, "Order")

            if result is None:
                logger.error("Order gagal: Tidak ada response dari MT5")
                return None

            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"❌ Order gagal: {result.retcode} - {result.comment}")
                if result.retcode == 10027:
                    logger.error(
                        "   Aktifkan tombol Algo Trading/AutoTrading di MT5 dan cek "
                        "Tools > Options > Expert Advisors > Allow algorithmic trading."
                    )
                return None

            logger.info(
                f"✅ Order berhasil: #{result.order} {order_type} {symbol} "
                f"Lot:{lot} @ {exec_price} SL:{sl} TP:{tp}"
            )

            return {
                "ticket": result.order,
                "symbol": symbol,
                "type": order_type,
                "volume": lot,
                "price": exec_price,
                "sl": sl,
                "tp": tp,
                "comment": comment,
                "retcode": result.retcode
            }

        except Exception as e:
            logger.error(f"❌ Error eksekusi order: {e}")
            return None

    def modify_position(self, ticket: int, sl: float = None, tp: float = None) -> bool:
        """Modifikasi SL/TP posisi"""
        if not MT5_AVAILABLE:
            logger.info(f"📊 [SIMULASI] Modify posisi #{ticket} SL:{sl} TP:{tp}")
            return True

        try:
            # Dapatkan posisi
            position = None
            positions = mt5.positions_get()
            if positions:
                for pos in positions:
                    if pos.ticket == ticket:
                        position = pos
                        break

            if position is None:
                logger.warning(f"⚠️ Posisi #{ticket} tidak ditemukan")
                return False

            request = {
                "action": mt5.TRADE_ACTION_SLTP,
                "symbol": position.symbol,
                "position": ticket,
                "sl": sl if sl is not None else position.sl,
                "tp": tp if tp is not None else position.tp,
            }

            result = mt5.order_send(request)

            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"❌ Modifikasi gagal: {result.retcode} - {result.comment}")
                return False

            logger.info(f"✅ Posisi #{ticket} dimodifikasi: SL={sl} TP={tp}")
            return True

        except Exception as e:
            logger.error(f"❌ Error modifikasi posisi: {e}")
            return False

    def close_position(self, ticket: int) -> bool:
        """Tutup posisi"""
        if not MT5_AVAILABLE:
            logger.info(f"📊 [SIMULASI] Tutup posisi #{ticket}")
            return True

        try:
            # Dapatkan posisi
            position = None
            positions = mt5.positions_get()
            if positions:
                for pos in positions:
                    if pos.ticket == ticket:
                        position = pos
                        break

            if position is None:
                logger.warning(f"⚠️ Posisi #{ticket} tidak ditemukan")
                return False

            # Tentukan harga close
            tick = mt5.symbol_info_tick(position.symbol)
            if tick is None:
                return False

            if position.type == mt5.ORDER_TYPE_BUY:
                close_price = tick.bid
                close_type = mt5.ORDER_TYPE_SELL
            else:
                close_price = tick.ask
                close_type = mt5.ORDER_TYPE_BUY

            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": position.symbol,
                "volume": position.volume,
                "type": close_type,
                "position": ticket,
                "price": close_price,
                "deviation": 10,
                "magic": 202401,
                "comment": "AI Bot Close",
                "type_time": mt5.ORDER_TIME_GTC,
            }

            result = self._order_send_with_filling_fallback(request, position.symbol, "Close posisi")

            if result is None:
                logger.error("Gagal tutup posisi: Tidak ada response dari MT5")
                return False

            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"❌ Gagal tutup posisi: {result.retcode}")
                return False

            logger.info(f"✅ Posisi #{ticket} berhasil ditutup")
            return True

        except Exception as e:
            logger.error(f"❌ Error menutup posisi: {e}")
            return False

    def calculate_lot_size(
        self,
        symbol: str,
        risk_percent: float,
        sl_pips: float,
        balance: float
    ) -> float:
        """Hitung ukuran lot berdasarkan risk management"""
        try:
            symbol_info = self.get_symbol_info(symbol)
            if symbol_info is None:
                return 0.01

            risk_amount = balance * risk_percent
            point = symbol_info["point"]
            contract_size = symbol_info["contract_size"]
            tick_value = symbol_info.get("tick_value", 1.0)

            # Hitung nilai pip
            if symbol == "XAUUSD":
                pip_value_per_lot = contract_size * point * 10
            elif "JPY" in symbol:
                pip_value_per_lot = contract_size * point * 100
            else:
                pip_value_per_lot = contract_size * point * 10

            # Hitung lot
            if sl_pips > 0 and pip_value_per_lot > 0:
                lot = risk_amount / (sl_pips * pip_value_per_lot)
            else:
                lot = 0.01

            # Bulatkan ke step lot
            lot_step = symbol_info.get("lot_step", 0.01)
            lot = round(lot / lot_step) * lot_step

            # Batasi lot
            min_lot = symbol_info.get("min_lot", 0.01)
            max_lot = min(symbol_info.get("max_lot", 100.0), 5.0)
            lot = max(min_lot, min(lot, max_lot))

            return round(lot, 2)

        except Exception as e:
            logger.error(f"❌ Error kalkulasi lot: {e}")
            return 0.01

    def check_spread(self, symbol: str) -> bool:
        """Cek apakah spread dalam batas wajar"""
        price = self.get_current_price(symbol)
        if price is None:
            return False

        max_spread = MAX_SPREAD_PIPS.get(symbol, 50)
        digits = SYMBOL_DIGITS.get(symbol, 5)
        point = 10 ** (-digits)

        spread_pips = price["spread"] / (point * 10)

        if spread_pips > max_spread:
            logger.warning(f"⚠️ Spread {symbol} terlalu tinggi: {spread_pips:.1f} pips (max: {max_spread})")
            return False

        return True


# Singleton instance
mt5_connector = MT5Connector()
