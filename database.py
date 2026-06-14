"""
database.py - Database Handler untuk AI Trading Bot
Menyimpan semua data trading, sinyal, dan histori
"""
import logging
import os
from datetime import datetime, date
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    create_engine, Column, Integer, Float, String,
    DateTime, Boolean, Text, Date, func
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from config import DATABASE_URL, DATA_DIR

logger = logging.getLogger(__name__)

# Pastikan direktori data ada
os.makedirs(DATA_DIR, exist_ok=True)

Base = declarative_base()


# ============================================================
# MODELS
# ============================================================

class Trade(Base):
    """Model untuk menyimpan data trade"""
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticket = Column(Integer, unique=True, nullable=True)
    pair = Column(String(20), nullable=False)
    trade_type = Column(String(10), nullable=False)       # BUY / SELL
    entry_price = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    stop_loss = Column(Float, nullable=False)
    take_profit = Column(Float, nullable=False)
    lot_size = Column(Float, nullable=False)
    profit = Column(Float, nullable=True)
    pips = Column(Float, nullable=True)
    confidence_score = Column(Float, nullable=False)
    entry_reason = Column(Text, nullable=True)
    status = Column(String(20), default="OPEN")            # OPEN / CLOSED / CANCELLED
    breakeven_active = Column(Boolean, default=False)
    trailing_stop_active = Column(Boolean, default=False)
    screenshot_path = Column(String(255), nullable=True)
    timeframe = Column(String(10), nullable=True)
    open_time = Column(DateTime, default=datetime.utcnow)
    close_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Signal(Base):
    """Model untuk menyimpan sinyal trading"""
    __tablename__ = "signals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pair = Column(String(20), nullable=False)
    signal_type = Column(String(10), nullable=False)      # BUY / SELL / NONE
    entry_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    confidence_score = Column(Float, nullable=False)
    trend_score = Column(Float, nullable=True)
    momentum_score = Column(Float, nullable=True)
    smc_score = Column(Float, nullable=True)
    volume_score = Column(Float, nullable=True)
    reason = Column(Text, nullable=True)
    executed = Column(Boolean, default=False)
    timeframe = Column(String(10), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AccountHistory(Base):
    """Model untuk menyimpan histori akun"""
    __tablename__ = "account_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    balance = Column(Float, nullable=False)
    equity = Column(Float, nullable=False)
    free_margin = Column(Float, nullable=False)
    margin_level = Column(Float, nullable=True)
    open_positions = Column(Integer, default=0)
    daily_profit = Column(Float, default=0.0)
    recorded_at = Column(DateTime, default=datetime.utcnow)


class AIModelMetrics(Base):
    """Model untuk menyimpan metrik AI"""
    __tablename__ = "ai_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pair = Column(String(20), nullable=False)
    model_version = Column(String(50), nullable=True)
    accuracy = Column(Float, nullable=True)
    precision = Column(Float, nullable=True)
    recall = Column(Float, nullable=True)
    f1_score = Column(Float, nullable=True)
    training_samples = Column(Integer, nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow)


class BotLog(Base):
    """Model untuk menyimpan log bot"""
    __tablename__ = "bot_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    level = Column(String(10), nullable=False)
    message = Column(Text, nullable=False)
    pair = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ============================================================
# DATABASE MANAGER
# ============================================================

class DatabaseManager:
    """Manager untuk semua operasi database"""

    def __init__(self):
        self.engine = None
        self.SessionLocal = None
        self._initialize()

    def _initialize(self):
        """Inisialisasi koneksi database"""
        try:
            connect_args = {}
            if "sqlite" in DATABASE_URL:
                connect_args = {"check_same_thread": False}
                self.engine = create_engine(
                    DATABASE_URL,
                    connect_args=connect_args,
                    poolclass=StaticPool
                )
            else:
                self.engine = create_engine(DATABASE_URL, pool_pre_ping=True)

            Base.metadata.create_all(bind=self.engine)
            self.SessionLocal = sessionmaker(
                autocommit=False, autoflush=False, bind=self.engine
            )
            logger.info("✅ Database berhasil diinisialisasi")
        except Exception as e:
            logger.error(f"❌ Gagal inisialisasi database: {e}")
            raise

    def get_session(self) -> Session:
        """Dapatkan sesi database"""
        return self.SessionLocal()

    # ==================== TRADE OPERATIONS ====================

    def save_trade(self, trade_data: Dict[str, Any]) -> Optional[Trade]:
        """Simpan trade baru ke database"""
        session = self.get_session()
        try:
            trade = Trade(**trade_data)
            session.add(trade)
            session.commit()
            session.refresh(trade)
            logger.info(f"💾 Trade disimpan: {trade_data.get('pair')} #{trade_data.get('ticket')}")
            return trade
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Gagal menyimpan trade: {e}")
            return None
        finally:
            session.close()

    def update_trade(self, ticket: int, update_data: Dict[str, Any]) -> bool:
        """Update data trade"""
        session = self.get_session()
        try:
            trade = session.query(Trade).filter(Trade.ticket == ticket).first()
            if trade:
                for key, value in update_data.items():
                    setattr(trade, key, value)
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Gagal update trade: {e}")
            return False
        finally:
            session.close()

    def close_trade(self, ticket: int, exit_price: float, profit: float, pips: float) -> bool:
        """Tutup trade dan simpan hasil"""
        return self.update_trade(ticket, {
            "exit_price": exit_price,
            "profit": profit,
            "pips": pips,
            "status": "CLOSED",
            "close_time": datetime.utcnow()
        })

    def get_open_trades(self) -> List[Trade]:
        """Dapatkan semua trade yang masih open"""
        session = self.get_session()
        try:
            return session.query(Trade).filter(Trade.status == "OPEN").all()
        finally:
            session.close()

    def get_trade_by_ticket(self, ticket: int) -> Optional[Trade]:
        """Dapatkan trade berdasarkan ticket"""
        session = self.get_session()
        try:
            return session.query(Trade).filter(Trade.ticket == ticket).first()
        finally:
            session.close()

    def get_trades_by_pair(self, pair: str, limit: int = 100) -> List[Trade]:
        """Dapatkan histori trade untuk pair tertentu"""
        session = self.get_session()
        try:
            return (session.query(Trade)
                    .filter(Trade.pair == pair)
                    .order_by(Trade.open_time.desc())
                    .limit(limit)
                    .all())
        finally:
            session.close()

    def get_today_trades(self) -> List[Trade]:
        """Dapatkan trade hari ini"""
        session = self.get_session()
        try:
            today = date.today()
            return (session.query(Trade)
                    .filter(func.date(Trade.open_time) == today)
                    .all())
        finally:
            session.close()

    def get_trades_summary(self, days: int = 7) -> Dict[str, Any]:
        """Dapatkan ringkasan trade"""
        session = self.get_session()
        try:
            from datetime import timedelta
            start_date = datetime.utcnow() - timedelta(days=days)

            trades = (session.query(Trade)
                      .filter(Trade.open_time >= start_date)
                      .filter(Trade.status == "CLOSED")
                      .all())

            if not trades:
                return {
                    "total_trades": 0, "win_trades": 0, "loss_trades": 0,
                    "winrate": 0, "total_profit": 0, "profit_factor": 0
                }

            win_trades = [t for t in trades if t.profit and t.profit > 0]
            loss_trades = [t for t in trades if t.profit and t.profit <= 0]
            total_profit = sum(t.profit for t in trades if t.profit)
            gross_profit = sum(t.profit for t in win_trades if t.profit)
            gross_loss = abs(sum(t.profit for t in loss_trades if t.profit))

            return {
                "total_trades": len(trades),
                "win_trades": len(win_trades),
                "loss_trades": len(loss_trades),
                "winrate": (len(win_trades) / len(trades) * 100) if trades else 0,
                "total_profit": total_profit,
                "profit_factor": (gross_profit / gross_loss) if gross_loss > 0 else 0
            }
        finally:
            session.close()

    def get_equity_curve(self, limit: int = 200) -> List[Dict]:
        """Dapatkan data equity curve"""
        session = self.get_session()
        try:
            records = (session.query(AccountHistory)
                       .order_by(AccountHistory.recorded_at.desc())
                       .limit(limit)
                       .all())
            return [
                {
                    "time": r.recorded_at.isoformat(),
                    "balance": r.balance,
                    "equity": r.equity
                }
                for r in reversed(records)
            ]
        finally:
            session.close()

    # ==================== SIGNAL OPERATIONS ====================

    def save_signal(self, signal_data: Dict[str, Any]) -> Optional[Signal]:
        """Simpan sinyal ke database"""
        session = self.get_session()
        try:
            signal = Signal(**signal_data)
            session.add(signal)
            session.commit()
            session.refresh(signal)
            return signal
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Gagal menyimpan sinyal: {e}")
            return None
        finally:
            session.close()

    def get_recent_signals(self, pair: str = None, limit: int = 50) -> List[Signal]:
        """Dapatkan sinyal terbaru"""
        session = self.get_session()
        try:
            query = session.query(Signal)
            if pair:
                query = query.filter(Signal.pair == pair)
            return query.order_by(Signal.created_at.desc()).limit(limit).all()
        finally:
            session.close()

    # ==================== ACCOUNT OPERATIONS ====================

    def save_account_snapshot(self, account_data: Dict[str, Any]) -> bool:
        """Simpan snapshot akun"""
        session = self.get_session()
        try:
            record = AccountHistory(**account_data)
            session.add(record)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Gagal menyimpan snapshot akun: {e}")
            return False
        finally:
            session.close()

    def get_latest_account(self) -> Optional[AccountHistory]:
        """Dapatkan snapshot akun terbaru"""
        session = self.get_session()
        try:
            return (session.query(AccountHistory)
                    .order_by(AccountHistory.recorded_at.desc())
                    .first())
        finally:
            session.close()

    # ==================== AI METRICS ====================

    def save_ai_metrics(self, metrics_data: Dict[str, Any]) -> bool:
        """Simpan metrik model AI"""
        session = self.get_session()
        try:
            metrics = AIModelMetrics(**metrics_data)
            session.add(metrics)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Gagal menyimpan metrik AI: {e}")
            return False
        finally:
            session.close()

    def get_closed_trades_for_training(self, pair: str = None, limit: int = 1000) -> List[Trade]:
        """Dapatkan trade tertutup untuk training AI"""
        session = self.get_session()
        try:
            query = (session.query(Trade)
                     .filter(Trade.status == "CLOSED")
                     .filter(Trade.confidence_score.isnot(None)))
            if pair:
                query = query.filter(Trade.pair == pair)
            return query.order_by(Trade.close_time.desc()).limit(limit).all()
        finally:
            session.close()

    # ==================== LOG OPERATIONS ====================

    def save_log(self, level: str, message: str, pair: str = None):
        """Simpan log ke database"""
        session = self.get_session()
        try:
            log = BotLog(level=level, message=message, pair=pair)
            session.add(log)
            session.commit()
        except Exception as e:
            session.rollback()
        finally:
            session.close()


# Singleton instance
db_manager = DatabaseManager()
