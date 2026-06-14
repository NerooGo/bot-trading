"""
backtester.py - Modul Backtesting
Menguji strategi dengan data historis minimal 3 tahun
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from config import (
    ATR_PERIOD, ATR_MULTIPLIER_SL, ATR_MULTIPLIER_TP,
    MIN_RISK_REWARD, ADX_MIN_TREND, RISK_PER_TRADE,
    SYMBOL_DIGITS
)
from signal_generator import SignalGenerator, TechnicalAnalysis

logger = logging.getLogger(__name__)


class BacktestResult:
    """Hasil backtesting"""

    def __init__(self):
        self.total_trades = 0
        self.win_trades = 0
        self.loss_trades = 0
        self.break_even_trades = 0
        self.total_return = 0.0
        self.max_drawdown = 0.0
        self.profit_factor = 0.0
        self.sharpe_ratio = 0.0
        self.winrate = 0.0
        self.avg_win = 0.0
        self.avg_loss = 0.0
        self.gross_profit = 0.0
        self.gross_loss = 0.0
        self.best_trade = 0.0
        self.worst_trade = 0.0
        self.equity_curve = []
        self.trades_list = []
        self.monthly_returns = {}
        self.pair = ""
        self.period_start = None
        self.period_end = None

    def calculate(self, initial_balance: float = 10000.0):
        """Hitung semua metrik setelah backtest"""
        if not self.trades_list:
            return

        profits = [t['profit'] for t in self.trades_list]
        wins = [p for p in profits if p > 0]
        losses = [p for p in profits if p < 0]

        self.total_trades = len(profits)
        self.win_trades = len(wins)
        self.loss_trades = len(losses)
        self.break_even_trades = profits.count(0)

        self.winrate = (self.win_trades / self.total_trades * 100) if self.total_trades > 0 else 0
        self.gross_profit = sum(wins) if wins else 0
        self.gross_loss = abs(sum(losses)) if losses else 0
        self.profit_factor = (self.gross_profit / self.gross_loss) if self.gross_loss > 0 else 0
        self.total_return = sum(profits)
        self.avg_win = np.mean(wins) if wins else 0
        self.avg_loss = np.mean(losses) if losses else 0
        self.best_trade = max(profits) if profits else 0
        self.worst_trade = min(profits) if profits else 0

        # Equity curve
        balance = initial_balance
        equity_values = [balance]
        for p in profits:
            balance += p
            equity_values.append(balance)
        self.equity_curve = equity_values

        # Max Drawdown
        peak = equity_values[0]
        max_dd = 0
        for eq in equity_values:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100
            max_dd = max(max_dd, dd)
        self.max_drawdown = max_dd

        # Sharpe Ratio (annualized)
        if len(profits) > 1:
            daily_returns = np.array(profits) / initial_balance
            avg_return = np.mean(daily_returns)
            std_return = np.std(daily_returns)
            if std_return > 0:
                # Annualize (252 trading days)
                self.sharpe_ratio = (avg_return / std_return) * np.sqrt(252)
            else:
                self.sharpe_ratio = 0

        # Monthly returns
        for trade in self.trades_list:
            month_key = trade['open_time'].strftime('%Y-%m')
            if month_key not in self.monthly_returns:
                self.monthly_returns[month_key] = 0
            self.monthly_returns[month_key] += trade['profit']

    def to_dict(self) -> Dict:
        """Konversi ke dictionary"""
        return {
            "pair": self.pair,
            "period_start": self.period_start.strftime('%Y-%m-%d') if self.period_start else None,
            "period_end": self.period_end.strftime('%Y-%m-%d') if self.period_end else None,
            "total_trades": self.total_trades,
            "win_trades": self.win_trades,
            "loss_trades": self.loss_trades,
            "winrate": round(self.winrate, 2),
            "total_return": round(self.total_return, 2),
            "total_return_pct": round(self.total_return / 10000 * 100, 2),
            "max_drawdown": round(self.max_drawdown, 2),
            "profit_factor": round(self.profit_factor, 2),
            "sharpe_ratio": round(self.sharpe_ratio, 2),
            "avg_win": round(self.avg_win, 2),
            "avg_loss": round(self.avg_loss, 2),
            "best_trade": round(self.best_trade, 2),
            "worst_trade": round(self.worst_trade, 2),
            "monthly_returns": self.monthly_returns,
            "equity_curve": self.equity_curve[-100:] if len(self.equity_curve) > 100 else self.equity_curve
        }

    def print_summary(self):
        """Print ringkasan hasil backtest"""
        print("\n" + "=" * 60)
        print(f"  HASIL BACKTESTING: {self.pair}")
        print("=" * 60)
        print(f"  Periode    : {self.period_start} - {self.period_end}")
        print(f"  Total Trade: {self.total_trades}")
        print(f"  Win / Loss : {self.win_trades} / {self.loss_trades}")
        print(f"  Winrate    : {self.winrate:.2f}%")
        print("-" * 60)
        print(f"  Total Return   : ${self.total_return:.2f}")
        print(f"  Profit Factor  : {self.profit_factor:.2f}")
        print(f"  Max Drawdown   : {self.max_drawdown:.2f}%")
        print(f"  Sharpe Ratio   : {self.sharpe_ratio:.2f}")
        print("-" * 60)
        print(f"  Avg Win    : ${self.avg_win:.2f}")
        print(f"  Avg Loss   : ${self.avg_loss:.2f}")
        print(f"  Best Trade : ${self.best_trade:.2f}")
        print(f"  Worst Trade: ${self.worst_trade:.2f}")
        print("=" * 60)


class Backtester:
    """Mesin backtesting utama"""

    def __init__(self):
        self.signal_gen = SignalGenerator()
        self.ta = TechnicalAnalysis()

    def run_backtest(
        self,
        pair: str,
        df_full: pd.DataFrame,
        initial_balance: float = 10000.0,
        warmup_candles: int = 200
    ) -> BacktestResult:
        """
        Jalankan backtest pada data historis

        Args:
            pair: Trading pair
            df_full: DataFrame dengan OHLCV data
            initial_balance: Balance awal untuk simulasi
            warmup_candles: Candle untuk warmup indikator
        """
        result = BacktestResult()
        result.pair = pair
        result.period_start = df_full.index[warmup_candles]
        result.period_end = df_full.index[-1]

        balance = initial_balance
        open_position = None  # Hanya 1 posisi per waktu untuk backtest sederhana

        logger.info(f"🔄 Mulai backtest {pair}: {len(df_full)} candles")

        for i in range(warmup_candles, len(df_full) - 1):
            current_bar = df_full.iloc[i]
            next_bar = df_full.iloc[i + 1]

            # ---- Cek posisi aktif ----
            if open_position is not None:
                exit_price, exit_reason = self._check_exit(open_position, next_bar)

                if exit_price is not None:
                    # Tutup posisi
                    profit = self._calculate_profit(
                        open_position, exit_price, balance, pair
                    )
                    balance += profit

                    trade_record = {
                        "open_time": open_position['open_time'],
                        "close_time": df_full.index[i + 1],
                        "pair": pair,
                        "type": open_position['type'],
                        "entry": open_position['entry'],
                        "exit": exit_price,
                        "sl": open_position['sl'],
                        "tp": open_position['tp'],
                        "lot": open_position['lot'],
                        "profit": profit,
                        "reason": exit_reason,
                        "confidence": open_position.get('confidence', 70)
                    }
                    result.trades_list.append(trade_record)
                    open_position = None

                    continue

            # ---- Generate sinyal jika tidak ada posisi ----
            if open_position is None:
                # Siapkan data untuk analisis
                df_m15 = df_full.iloc[max(0, i - 200):i + 1]
                df_m5 = df_full.iloc[max(0, i - 100):i + 1]

                # Generate sinyal menggunakan data historis
                signal_data = self._generate_backtest_signal(
                    pair, df_m15, df_m5, current_bar
                )

                if signal_data is not None:
                    entry_price = current_bar['Close']
                    signal_data['entry'] = entry_price   # inject entry untuk lot calc
                    lot = self._calculate_lot(balance, signal_data, pair)

                    open_position = {
                        'type': signal_data['type'],
                        'entry': entry_price,
                        'sl': signal_data['sl'],
                        'tp': signal_data['tp'],
                        'lot': lot,
                        'open_time': df_full.index[i],
                        'confidence': signal_data.get('confidence', 70)
                    }

        result.calculate(initial_balance)
        return result

    def _generate_backtest_signal(
        self,
        pair: str,
        df_m15: pd.DataFrame,
        df_m5: pd.DataFrame,
        current_bar
    ) -> Optional[Dict]:
        """Generate sinyal untuk backtesting (simplified)"""
        try:
            if len(df_m15) < 100:
                return None

            close = df_m15['Close']
            high = df_m15['High']
            low = df_m15['Low']

            # Trend filter
            ema9 = self.ta.ema(close, 9).iloc[-1]
            ema21 = self.ta.ema(close, 21).iloc[-1]
            ema50 = self.ta.ema(close, 50).iloc[-1]
            ema200 = self.ta.ema(close, 200).iloc[-1]

            # ADX filter
            adx = self.ta.adx(high, low, close).iloc[-1]
            if adx < ADX_MIN_TREND:
                return None

            # ATR untuk SL/TP
            atr = self.ta.atr(high, low, close).iloc[-1]
            current_price = close.iloc[-1]

            # RSI
            rsi = self.ta.rsi(close).iloc[-1]

            # MACD
            macd_line, signal_line, histogram = self.ta.macd(close)
            macd_val = macd_line.iloc[-1]
            signal_val = signal_line.iloc[-1]

            # Tentukan arah
            signal_type = None
            confidence = 0

            # Bullish setup
            if (ema9 > ema21 > ema50 and
                    current_price > ema200 and
                    40 < rsi < 70 and
                    macd_val > signal_val):
                signal_type = "BUY"
                confidence = 70 + min(20, adx - ADX_MIN_TREND)

            # Bearish setup
            elif (ema9 < ema21 < ema50 and
                  current_price < ema200 and
                  30 < rsi < 65 and
                  macd_val < signal_val):
                signal_type = "SELL"
                confidence = 70 + min(20, adx - ADX_MIN_TREND)

            if signal_type is None or confidence < 70:
                return None

            # Hitung SL/TP
            sl_dist = atr * ATR_MULTIPLIER_SL
            tp_dist = atr * ATR_MULTIPLIER_TP

            digits = SYMBOL_DIGITS.get(pair, 5)

            if signal_type == "BUY":
                sl = round(current_price - sl_dist, digits)
                tp = round(current_price + tp_dist, digits)
            else:
                sl = round(current_price + sl_dist, digits)
                tp = round(current_price - tp_dist, digits)

            # Verifikasi RR
            sl_dist_actual = abs(current_price - sl)
            tp_dist_actual = abs(current_price - tp)
            rr = tp_dist_actual / sl_dist_actual if sl_dist_actual > 0 else 0

            if rr < (MIN_RISK_REWARD - 0.05):
                return None

            return {
                "type": signal_type,
                "sl": sl,
                "tp": tp,
                "rr": rr,
                "confidence": min(95, confidence)
            }

        except Exception as e:
            return None

    def _check_exit(self, position: Dict, next_bar) -> Tuple[Optional[float], str]:
        """Cek apakah posisi perlu ditutup"""
        pos_type = position['type']
        sl = position['sl']
        tp = position['tp']

        if pos_type == "BUY":
            if next_bar['Low'] <= sl:
                return sl, "SL_HIT"
            if next_bar['High'] >= tp:
                return tp, "TP_HIT"

        elif pos_type == "SELL":
            if next_bar['High'] >= sl:
                return sl, "SL_HIT"
            if next_bar['Low'] <= tp:
                return tp, "TP_HIT"

        return None, ""

    def _calculate_profit(
        self,
        position: Dict,
        exit_price: float,
        balance: float,
        pair: str
    ) -> float:
        """Hitung profit dari trade"""
        entry = position['entry']
        lot = position['lot']
        pos_type = position['type']

        if pos_type == "BUY":
            price_diff = exit_price - entry
        else:
            price_diff = entry - exit_price

        # Nilai pip per lot
        if pair == "XAUUSD":
            pip_value = 100 * 0.01  # 100 oz * $0.01
        elif "JPY" in pair:
            pip_value = 100000 * 0.01 / exit_price
        else:
            pip_value = 100000 * 0.0001

        if pair == "XAUUSD":
            profit = price_diff * lot * 100
        elif "JPY" in pair:
            profit = (price_diff / 0.01) * lot * pip_value
        else:
            profit = (price_diff / 0.0001) * lot * pip_value

        return round(profit, 2)

    def _calculate_lot(self, balance: float, signal: Dict, pair: str) -> float:
        """Hitung lot untuk backtest - fixed version"""
        risk_amount = balance * RISK_PER_TRADE

        # sl_dist = jarak SL dari entry (bukan nilai SL mentah)
        entry = signal.get('entry', 0)
        sl    = signal.get('sl', 0)
        sl_dist = abs(entry - sl)

        if sl_dist == 0:
            return 0.01

        if pair == "XAUUSD":
            # 1 lot XAUUSD = 100 oz, pip = $0.01
            pip_size  = 0.01
            pip_value = 100 * pip_size   # $1 per 0.01
            sl_pips   = sl_dist / pip_size
        elif "JPY" in pair:
            pip_size  = 0.01
            pip_value = 100000 * pip_size / 100  # approx
            sl_pips   = sl_dist / pip_size
        else:
            pip_size  = 0.0001
            pip_value = 100000 * pip_size   # $10 per pip per lot
            sl_pips   = sl_dist / pip_size

        if pip_value > 0 and sl_pips > 0:
            lot = risk_amount / (sl_pips * pip_value)
        else:
            lot = 0.01

        lot = max(0.01, min(5.0, round(lot, 2)))
        return lot

    def run_multi_pair_backtest(
        self,
        pairs_data: Dict[str, pd.DataFrame],
        initial_balance: float = 10000.0
    ) -> Dict[str, Dict]:
        """Jalankan backtest untuk semua pair"""
        results = {}

        for pair, df in pairs_data.items():
            logger.info(f"📊 Backtest {pair}...")
            try:
                result = self.run_backtest(pair, df, initial_balance)
                result.print_summary()
                results[pair] = result.to_dict()
            except Exception as e:
                logger.error(f"❌ Error backtest {pair}: {e}")
                results[pair] = {"error": str(e)}

        return results


def generate_sample_data(pair: str, years: int = 3, timeframe_minutes: int = 15) -> pd.DataFrame:
    """
    Generate data historis simulasi untuk testing backtest
    Dalam produksi, gunakan data dari MT5 atau provider data historis
    """
    np.random.seed(hash(pair) % 2 ** 31)

    base_prices = {
        "XAUUSD": 1800.0, "EURUSD": 1.0800,
        "GBPUSD": 1.2400, "USDJPY": 130.0
    }

    total_candles = years * 365 * 24 * 60 // timeframe_minutes
    base = base_prices.get(pair, 1.0)
    volatility = base * 0.0008

    # Generate trend-following price series
    returns = np.random.normal(0.00002, volatility / base, total_candles)

    # Tambahkan trend dan siklus
    trend = np.linspace(0, 0.15, total_candles)  # 15% growth over period
    cycle = 0.1 * np.sin(np.linspace(0, 20 * np.pi, total_candles))
    noise = returns

    price_series = base * np.exp(np.cumsum(noise) + trend * 0.1 + cycle * 0.01)

    dates = pd.date_range(
        end=datetime.now(),
        periods=total_candles,
        freq=f'{timeframe_minutes}min'
    )

    df = pd.DataFrame(index=dates)
    df['Close'] = price_series
    df['Open'] = df['Close'].shift(1).fillna(df['Close'])

    # High dan Low
    atr_approx = volatility * 2
    df['High'] = df[['Open', 'Close']].max(axis=1) + abs(np.random.normal(0, atr_approx * 0.3, total_candles))
    df['Low'] = df[['Open', 'Close']].min(axis=1) - abs(np.random.normal(0, atr_approx * 0.3, total_candles))

    # Volume
    df['Volume'] = np.random.randint(100, 2000, total_candles).astype(float)
    # Volume lebih tinggi saat volatilitas tinggi
    price_range = df['High'] - df['Low']
    vol_multiplier = price_range / price_range.mean()
    df['Volume'] = (df['Volume'] * vol_multiplier).round()

    return df