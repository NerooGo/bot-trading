"""
main.py - Entry Point Utama AI Trading Bot
Mengkoordinasikan semua komponen sistem
"""
import logging
import os
import sys
import time
import signal
import threading
from datetime import datetime, date

# Setup logging sebelum import lainnya
from config import LOG_DIR, LOG_FILE, LOG_LEVEL, CHECK_INTERVAL_SECONDS, TRADING_PAIRS

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs("data", exist_ok=True)
os.makedirs("models", exist_ok=True)
os.makedirs("screenshots", exist_ok=True)

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class AITradingBot:
    """Bot Trading AI Utama"""

    def __init__(self):
        self.running = False
        self.iteration = 0
        self.last_account_snapshot = None
        self.last_daily_report = None
        self.last_retrain_check = None

        logger.info("=" * 70)
        logger.info("  🤖 AI TRADING BOT - Sistem Dimulai")
        logger.info("  Pairs: " + " | ".join(TRADING_PAIRS))
        logger.info("=" * 70)

        # Inisialisasi semua komponen
        self._init_components()

    def _init_components(self):
        """Inisialisasi semua komponen"""
        logger.info("⚙️  Inisialisasi komponen...")

        from database import db_manager
        from mt5_connector import mt5_connector
        from signal_generator import signal_generator
        from ai_model import ai_manager
        from risk_management import risk_manager, PositionMonitor
        from trade_executor import TradeExecutor

        self.db = db_manager
        self.mt5 = mt5_connector
        self.signal_gen = signal_generator
        self.ai = ai_manager
        self.risk_mgr = risk_manager

        self.executor = TradeExecutor(
            mt5_connector=self.mt5,
            risk_manager=self.risk_mgr,
            ai_manager=self.ai,
            db_manager=self.db
        )

        self.position_monitor = PositionMonitor(self.mt5, self.risk_mgr)

        logger.info("✅ Semua komponen berhasil diinisialisasi")

    def start(self):
        """Mulai bot trading"""
        # Koneksi MT5
        logger.info("🔌 Menghubungkan ke MetaTrader 5...")
        if not self.mt5.connect():
            logger.error("❌ Gagal terhubung ke MT5. Periksa konfigurasi .env")
            logger.info("💡 Mode Simulasi: Bot akan berjalan tanpa MT5 nyata")

        # Tampilkan info akun
        account = self.mt5.get_account_info()
        if account:
            logger.info(
                f"💰 Akun: {account.get('login')} | "
                f"Balance: ${account.get('balance', 0):,.2f} | "
                f"Leverage: 1:{account.get('leverage', 0)}"
            )

        self.running = True
        logger.info(f"🚀 Bot aktif! Interval pengecekan: {CHECK_INTERVAL_SECONDS} detik")
        logger.info("   Tekan Ctrl+C untuk menghentikan\n")

        # Main loop
        self._main_loop()

    def _main_loop(self):
        """Loop utama bot"""
        while self.running:
            try:
                self.iteration += 1
                now = datetime.now()

                logger.info(f"\n{'─' * 60}")
                logger.info(f"🔄 Iterasi #{self.iteration} | {now.strftime('%Y-%m-%d %H:%M:%S')}")

                # Cek koneksi MT5
                if not self.mt5.is_connected():
                    logger.warning("⚠️ MT5 terputus, mencoba reconnect...")
                    self.mt5.reconnect()
                    time.sleep(5)
                    continue

                # 1. Update snapshot akun
                self._update_account_snapshot()

                # 2. Monitor & update posisi aktif
                self._monitor_positions()

                # 3. Cek dan eksekusi sinyal baru
                self._scan_and_trade()

                # 4. Auto retrain AI jika diperlukan
                self._auto_retrain()

                # Tunggu interval berikutnya
                logger.info(f"⏳ Menunggu {CHECK_INTERVAL_SECONDS} detik...\n")
                self._sleep_interruptible(CHECK_INTERVAL_SECONDS)

            except KeyboardInterrupt:
                logger.info("\n⛔ Bot dihentikan oleh user")
                break
            except Exception as e:
                logger.error(f"❌ Error di main loop: {e}", exc_info=True)
                self._sleep_interruptible(30)

        self.stop()

    def _update_account_snapshot(self):
        """Simpan snapshot akun ke database"""
        try:
            account = self.mt5.get_account_info()
            if not account:
                return

            positions = self.mt5.get_open_positions()
            today_trades = self.db.get_today_trades()
            today_profit = sum(t.profit or 0 for t in today_trades)

            self.db.save_account_snapshot({
                "balance": account.get('balance', 0),
                "equity": account.get('equity', 0),
                "free_margin": account.get('free_margin', 0),
                "margin_level": account.get('margin_level', 0),
                "open_positions": len(positions),
                "daily_profit": today_profit
            })

        except Exception as e:
            logger.error(f"❌ Error update snapshot: {e}")

    def _monitor_positions(self):
        """Monitor posisi aktif - trailing stop & break even"""
        try:
            positions = self.mt5.get_open_positions()
            if not positions:
                logger.info("📊 Tidak ada posisi aktif")
                return

            logger.info(f"📊 Memantau {len(positions)} posisi aktif:")

            # Kumpulkan ATR untuk semua pair dengan posisi
            atr_values = {}
            for pos in positions:
                symbol = pos['symbol']
                if symbol not in atr_values:
                    df = self.mt5.get_candles(symbol, "M15", 50)
                    if df is not None and len(df) > 14:
                        from signal_generator import TechnicalAnalysis
                        ta = TechnicalAnalysis()
                        atr = ta.atr(df['High'], df['Low'], df['Close']).iloc[-1]
                        atr_values[symbol] = atr

                logger.info(
                    f"  #{pos['ticket']} {pos['type']} {pos['symbol']} "
                    f"Profit: ${pos['profit']:.2f} | "
                    f"Price: {pos['current_price']}"
                )

            # Update trailing stop dan break even
            self.position_monitor.update_all_positions(atr_values)

        except Exception as e:
            logger.error(f"❌ Error monitor posisi: {e}")

    def _scan_and_trade(self):
        """Scan semua pair dan eksekusi trade jika ada sinyal"""
        logger.info(f"🔍 Scanning {len(TRADING_PAIRS)} pair...")

        # Update winrate untuk risk management
        try:
            weekly = self.db.get_trades_summary(days=7)
            winrate = weekly['winrate'] / 100
            self.risk_mgr.update_risk_multiplier(winrate)
        except Exception:
            pass

        for pair in TRADING_PAIRS:
            try:
                self._analyze_and_trade(pair)
                time.sleep(0.5)  # Jeda antar pair
            except Exception as e:
                logger.error(f"❌ Error analisis {pair}: {e}")

    def _analyze_and_trade(self, pair: str):
        """Analisis satu pair dan eksekusi jika ada sinyal"""
        logger.info(f"\n  📈 Analisis {pair}...")

        # Ambil data multi-timeframe
        df_m5 = self.mt5.get_candles(pair, "M5", 200)
        df_m15 = self.mt5.get_candles(pair, "M15", 300)
        df_h1 = self.mt5.get_candles(pair, "H1", 200)

        if df_m5 is None or df_m15 is None or df_h1 is None:
            logger.warning(f"  ⚠️ Data tidak lengkap untuk {pair}")
            return

        if len(df_m5) < 100 or len(df_m15) < 100 or len(df_h1) < 50:
            logger.warning(f"  ⚠️ Data terlalu sedikit untuk {pair}")
            return

        # Generate sinyal
        signal = self.signal_gen.generate_signal(pair, df_m5, df_m15, df_h1)

        if signal.signal_type == "NONE":
            logger.info(f"  ➡️  {pair}: {signal.reason}")
            return

        logger.info(
            f"  🎯 Sinyal {signal.signal_type} terdeteksi! "
            f"Confidence: {signal.confidence_score:.1f}% | "
            f"RR: 1:{signal.risk_reward:.1f}"
        )

        # Proses sinyal (termasuk AI filter + eksekusi)
        result = self.executor.process_signal(signal, df_m15, df_h1)

        if result:
            logger.info(f"  ✅ Trade berhasil dieksekusi untuk {pair}!")
        else:
            logger.info(f"  ⏭️  Trade di-skip untuk {pair}")

    def _auto_retrain(self):
        """Auto retrain model AI jika diperlukan"""
        try:
            now = datetime.now()

            # Cek setiap jam
            if (self.last_retrain_check is None or
                    (now - self.last_retrain_check).total_seconds() > 3600):

                self.last_retrain_check = now
                logger.info("🤖 Mengecek kebutuhan retrain AI...")
                self.ai.auto_retrain_if_needed(self.db)

        except Exception as e:
            logger.error(f"❌ Error auto retrain: {e}")

    def _send_daily_report_if_needed(self):
        """Kirim laporan harian pada jam tertentu"""
        try:
            now = datetime.now()
            today = now.date()

            # Kirim laporan jam 23:55
            if now.hour == 23 and now.minute >= 55:
                if self.last_daily_report != today:
                    self.last_daily_report = today

                    account = self.mt5.get_account_info()
                    today_trades = self.db.get_today_trades()
                    today_profit = sum(t.profit or 0 for t in today_trades)
                    today_wins = sum(1 for t in today_trades if (t.profit or 0) > 0)
                    today_wr = (today_wins / len(today_trades) * 100) if today_trades else 0

                    logger.info(
                        f"Laporan harian: Balance={account.get('balance', 0):,.2f} | "
                        f"Equity={account.get('equity', 0):,.2f} | "
                        f"Profit={today_profit:,.2f} | Trades={len(today_trades)} | "
                        f"Winrate={today_wr:.1f}%"
                    )

        except Exception as e:
            logger.error(f"❌ Error kirim laporan harian: {e}")

    def _sleep_interruptible(self, seconds: int):
        """Sleep yang bisa diinterupsi"""
        for _ in range(seconds):
            if not self.running:
                break
            time.sleep(1)

    def stop(self):
        """Hentikan bot"""
        self.running = False
        logger.info("⛔ Menghentikan bot...")

        try:
            self.mt5.disconnect()
        except Exception:
            pass

        logger.info("✅ Bot berhasil dihentikan")


def signal_handler(signum, frame):
    """Handler untuk SIGINT/SIGTERM"""
    logger.info("\n⛔ Sinyal stop diterima...")
    sys.exit(0)


def run_backtest_mode():
    """Mode backtesting standalone"""
    logger.info("📊 Mode Backtesting...")
    from backtester import Backtester, generate_sample_data

    bt = Backtester()
    results = {}

    for pair in TRADING_PAIRS:
        logger.info(f"\n🔄 Backtest {pair}...")
        df = generate_sample_data(pair, years=3)
        result = bt.run_backtest(pair, df, initial_balance=10000.0)
        result.print_summary()
        results[pair] = result.to_dict()

    # Ringkasan keseluruhan
    logger.info("\n" + "=" * 60)
    logger.info("  RINGKASAN SEMUA PAIR")
    logger.info("=" * 60)
    for pair, r in results.items():
        if 'error' not in r:
            logger.info(
                f"  {pair}: WR={r['winrate']:.1f}% | "
                f"PF={r['profit_factor']:.2f} | "
                f"DD={r['max_drawdown']:.1f}% | "
                f"Return=${r['total_return']:.0f}"
            )


def run_dashboard_mode():
    """Mode dashboard saja"""
    logger.info("🌐 Mode Dashboard...")
    from dashboard import run_dashboard
    run_dashboard(debug=True)


def run_bot_with_dashboard():
    """Jalankan bot dan dashboard secara bersamaan"""

    # Jalankan dashboard di thread terpisah
    from dashboard import run_dashboard

    dashboard_thread = threading.Thread(
        target=run_dashboard,
        kwargs={'debug': False},
        daemon=True
    )
    dashboard_thread.start()
    logger.info("🌐 Dashboard thread dimulai")

    # Jalankan bot di main thread
    bot = AITradingBot()
    bot.start()


if __name__ == "__main__":
    # Setup signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Parse argument
    mode = sys.argv[1] if len(sys.argv) > 1 else "bot"

    logger.info(f"🚀 Mode: {mode.upper()}")

    if mode == "backtest":
        run_backtest_mode()

    elif mode == "dashboard":
        run_dashboard_mode()

    elif mode == "full":
        # Jalankan bot + dashboard
        run_bot_with_dashboard()

    else:
        # Default: jalankan bot saja
        bot = AITradingBot()
        try:
            bot.start()
        except KeyboardInterrupt:
            bot.stop()
        except Exception as e:
            logger.error(f"❌ Fatal error: {e}", exc_info=True)
            bot.stop()
            sys.exit(1)
