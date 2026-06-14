"""
dashboard.py - Dashboard Web AI Trading Bot
Menggunakan Flask + SocketIO untuk real-time updates
"""
import logging
import os
from datetime import datetime, timedelta
from typing import Dict, Any

from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit
from flask_cors import CORS

from config import (
    FLASK_SECRET_KEY, DASHBOARD_PORT, DASHBOARD_HOST,
    TRADING_PAIRS
)

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# Import lazy untuk menghindari circular imports
_db_manager = None
_mt5_connector = None
_ai_manager = None
_risk_manager = None


def get_db():
    global _db_manager
    if _db_manager is None:
        from database import db_manager
        _db_manager = db_manager
    return _db_manager


def get_mt5():
    global _mt5_connector
    if _mt5_connector is None:
        from mt5_connector import mt5_connector
        _mt5_connector = mt5_connector
    return _mt5_connector


def get_ai():
    global _ai_manager
    if _ai_manager is None:
        from ai_model import ai_manager
        _ai_manager = ai_manager
    return _ai_manager


def get_risk():
    global _risk_manager
    if _risk_manager is None:
        from risk_management import risk_manager
        _risk_manager = risk_manager
    return _risk_manager


# ============================================================
# ROUTES
# ============================================================

@app.route('/')
def index():
    """Dashboard utama"""
    return render_template('dashboard.html')


@app.route('/api/account')
def api_account():
    """API: Informasi akun"""
    try:
        mt5 = get_mt5()
        account = mt5.get_account_info()
        return jsonify({"status": "ok", "data": account})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/positions')
def api_positions():
    """API: Posisi terbuka"""
    try:
        mt5 = get_mt5()
        positions = mt5.get_open_positions()
        return jsonify({"status": "ok", "data": positions, "count": len(positions)})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/stats')
def api_stats():
    """API: Statistik trading"""
    try:
        db = get_db()

        # Today stats
        today_trades = db.get_today_trades()
        today_profit = sum(t.profit or 0 for t in today_trades)
        today_wins = sum(1 for t in today_trades if (t.profit or 0) > 0)
        today_winrate = (today_wins / len(today_trades) * 100) if today_trades else 0

        # Weekly stats
        weekly = db.get_trades_summary(days=7)

        # Monthly stats
        monthly = db.get_trades_summary(days=30)

        return jsonify({
            "status": "ok",
            "data": {
                "today": {
                    "trade_count": len(today_trades),
                    "profit": round(today_profit, 2),
                    "winrate": round(today_winrate, 1)
                },
                "weekly": {
                    "total_trades": weekly['total_trades'],
                    "winrate": round(weekly['winrate'], 1),
                    "total_profit": round(weekly['total_profit'], 2),
                    "profit_factor": round(weekly['profit_factor'], 2)
                },
                "monthly": {
                    "total_trades": monthly['total_trades'],
                    "winrate": round(monthly['winrate'], 1),
                    "total_profit": round(monthly['total_profit'], 2),
                    "profit_factor": round(monthly['profit_factor'], 2)
                }
            }
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/equity_curve')
def api_equity_curve():
    """API: Data equity curve"""
    try:
        db = get_db()
        equity_data = db.get_equity_curve(limit=200)
        return jsonify({"status": "ok", "data": equity_data})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/recent_trades')
def api_recent_trades():
    """API: Trade terbaru"""
    try:
        db = get_db()
        limit = request.args.get('limit', 50, type=int)
        pair = request.args.get('pair', None)

        if pair:
            trades_raw = db.get_trades_by_pair(pair, limit)
        else:
            # Get all recent trades
            from sqlalchemy import desc
            session = db.get_session()
            from database import Trade
            trades_raw = session.query(Trade).order_by(
                desc(Trade.open_time)
            ).limit(limit).all()
            session.close()

        trades = []
        for t in trades_raw:
            trades.append({
                "id": t.id,
                "ticket": t.ticket,
                "pair": t.pair,
                "type": t.trade_type,
                "entry": t.entry_price,
                "exit": t.exit_price,
                "sl": t.stop_loss,
                "tp": t.take_profit,
                "lot": t.lot_size,
                "profit": t.profit,
                "confidence": t.confidence_score,
                "status": t.status,
                "open_time": t.open_time.isoformat() if t.open_time else None,
                "close_time": t.close_time.isoformat() if t.close_time else None,
                "reason": t.entry_reason
            })

        return jsonify({"status": "ok", "data": trades})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/ai_status')
def api_ai_status():
    """API: Status model AI"""
    try:
        ai = get_ai()
        statuses = ai.get_all_status()
        return jsonify({"status": "ok", "data": statuses})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/risk_status')
def api_risk_status():
    """API: Status risk management"""
    try:
        risk = get_risk()
        status = risk.get_status()
        return jsonify({"status": "ok", "data": status})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/signals')
def api_signals():
    """API: Sinyal terbaru"""
    try:
        db = get_db()
        pair = request.args.get('pair', None)
        signals_raw = db.get_recent_signals(pair=pair, limit=30)

        signals = []
        for s in signals_raw:
            signals.append({
                "id": s.id,
                "pair": s.pair,
                "type": s.signal_type,
                "entry": s.entry_price,
                "confidence": s.confidence_score,
                "executed": s.executed,
                "reason": s.reason,
                "time": s.created_at.isoformat() if s.created_at else None
            })

        return jsonify({"status": "ok", "data": signals})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/winrate_trend')
def api_winrate_trend():
    """API: Tren winrate per hari (30 hari terakhir)"""
    try:
        db = get_db()
        from database import Trade
        from sqlalchemy import func

        session = db.get_session()
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)

        trades = session.query(Trade).filter(
            Trade.open_time >= thirty_days_ago,
            Trade.status == "CLOSED"
        ).order_by(Trade.open_time).all()
        session.close()

        # Group by day
        daily_data = {}
        for t in trades:
            day = t.open_time.strftime('%Y-%m-%d')
            if day not in daily_data:
                daily_data[day] = {'wins': 0, 'total': 0}
            daily_data[day]['total'] += 1
            if (t.profit or 0) > 0:
                daily_data[day]['wins'] += 1

        trend = []
        for day, data in sorted(daily_data.items()):
            wr = (data['wins'] / data['total'] * 100) if data['total'] > 0 else 0
            trend.append({
                "date": day,
                "winrate": round(wr, 1),
                "trades": data['total']
            })

        return jsonify({"status": "ok", "data": trend})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/backtest', methods=['POST'])
def api_run_backtest():
    """API: Jalankan backtest"""
    try:
        data = request.get_json()
        pair = data.get('pair', 'EURUSD')
        years = data.get('years', 3)
        initial_balance = data.get('balance', 10000)

        from backtester import Backtester, generate_sample_data
        bt = Backtester()

        df = generate_sample_data(pair, years=years)
        result = bt.run_backtest(pair, df, initial_balance=initial_balance)

        return jsonify({"status": "ok", "data": result.to_dict()})
    except Exception as e:
        logger.error(f"❌ Error backtest: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/api/dashboard_data')
def api_dashboard_data():
    """API: Semua data dashboard dalam satu request"""
    try:
        mt5 = get_mt5()
        db = get_db()
        risk = get_risk()
        ai = get_ai()

        account = mt5.get_account_info()
        positions = mt5.get_open_positions()
        today_trades = db.get_today_trades()
        weekly = db.get_trades_summary(days=7)
        monthly = db.get_trades_summary(days=30)
        ai_statuses = ai.get_all_status()
        risk_status = risk.get_status()

        today_profit = sum(t.profit or 0 for t in today_trades)
        today_wins = sum(1 for t in today_trades if (t.profit or 0) > 0)
        today_wr = (today_wins / len(today_trades) * 100) if today_trades else 0

        # Active pairs
        active_pairs = list(set(p['symbol'] for p in positions))

        return jsonify({
            "status": "ok",
            "data": {
                "account": account,
                "positions": positions,
                "positions_count": len(positions),
                "today": {
                    "trade_count": len(today_trades),
                    "profit": round(today_profit, 2),
                    "winrate": round(today_wr, 1)
                },
                "weekly_winrate": round(weekly['winrate'], 1),
                "monthly_winrate": round(monthly['winrate'], 1),
                "active_pairs": active_pairs,
                "ai_models": ai_statuses,
                "risk": risk_status,
                "timestamp": datetime.now().isoformat()
            }
        })
    except Exception as e:
        logger.error(f"❌ Error dashboard data: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================
# SOCKET.IO EVENTS
# ============================================================

@socketio.on('connect')
def on_connect():
    logger.info("🔌 Client dashboard terhubung")
    emit('connected', {'message': 'Terhubung ke AI Trading Bot'})


@socketio.on('disconnect')
def on_disconnect():
    logger.info("🔌 Client dashboard terputus")


@socketio.on('request_update')
def on_request_update():
    """Client meminta update data"""
    try:
        from flask import current_app
        with current_app.app_context():
            # Kirim data terbaru
            emit('dashboard_update', get_live_data())
    except Exception as e:
        emit('error', {'message': str(e)})


def get_live_data() -> Dict[str, Any]:
    """Kumpulkan data live untuk dashboard"""
    try:
        mt5 = get_mt5()
        db = get_db()

        account = mt5.get_account_info()
        positions = mt5.get_open_positions()
        today_trades = db.get_today_trades()
        today_profit = sum(t.profit or 0 for t in today_trades)

        return {
            "balance": account.get('balance', 0),
            "equity": account.get('equity', 0),
            "free_margin": account.get('free_margin', 0),
            "open_positions": len(positions),
            "today_profit": round(today_profit, 2),
            "today_trades": len(today_trades),
            "positions": positions,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {"error": str(e)}


def broadcast_update(data: Dict):
    """Broadcast update ke semua client dashboard"""
    try:
        socketio.emit('dashboard_update', data)
    except Exception as e:
        logger.error(f"❌ Error broadcast: {e}")


def broadcast_trade_event(event_type: str, data: Dict):
    """Broadcast event trading ke dashboard"""
    try:
        socketio.emit('trade_event', {
            "type": event_type,
            "data": data,
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"❌ Error broadcast trade event: {e}")


def run_dashboard(debug: bool = False):
    """Jalankan dashboard server"""
    logger.info(f"🌐 Dashboard berjalan di http://{DASHBOARD_HOST}:{DASHBOARD_PORT}")
    socketio.run(
        app,
        host=DASHBOARD_HOST,
        port=DASHBOARD_PORT,
        debug=debug,
        use_reloader=False
    )


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    run_dashboard(debug=True)
