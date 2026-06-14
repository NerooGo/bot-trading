"""
ai_model.py - Model Machine Learning untuk Filter Sinyal
Menggunakan XGBoost + feature engineering dari histori trade
"""
import logging
import os
import pickle
from datetime import datetime
from typing import Optional, Dict, List, Tuple, Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False
    logger_temp = logging.getLogger(__name__)
    logger_temp.warning("XGBoost tidak tersedia, menggunakan GradientBoosting")

import joblib

from config import (
    MODELS_DIR, MIN_TRAINING_SAMPLES, TRADING_PAIRS,
    RETRAIN_INTERVAL_HOURS, AI_SKIP_CONFIDENCE
)
from signal_generator import SignalResult

logger = logging.getLogger(__name__)
os.makedirs(MODELS_DIR, exist_ok=True)


class FeatureExtractor:
    """Ekstraksi fitur untuk model ML"""

    @staticmethod
    def extract_features(signal: SignalResult, df_m15: pd.DataFrame, df_h1: pd.DataFrame) -> Dict[str, float]:
        """Ekstrak fitur dari sinyal dan data pasar"""
        features = {}

        try:
            # Fitur dari sinyal
            features['trend_score'] = signal.trend_score
            features['momentum_score'] = signal.momentum_score
            features['smc_score'] = signal.smc_score
            features['volume_score'] = signal.volume_score
            features['risk_reward'] = signal.risk_reward
            features['is_buy'] = 1 if signal.signal_type == "BUY" else 0

            # Fitur dari detail sinyal
            details = signal.details
            features['adx'] = details.get('adx', 25)
            features['rsi'] = details.get('rsi', 50)
            features['bos'] = 1 if details.get('bos', False) else 0
            features['choch'] = 1 if details.get('choch', False) else 0
            features['liquidity_grab'] = 1 if details.get('liquidity_grab', False) else 0

            # Fitur dari data M15
            if len(df_m15) >= 20:
                close = df_m15['Close']
                high = df_m15['High']
                low = df_m15['Low']
                volume = df_m15.get('Volume', pd.Series([0] * len(df_m15)))

                # Price action features
                features['price_change_5'] = (close.iloc[-1] - close.iloc[-5]) / close.iloc[-5] * 100
                features['price_change_10'] = (close.iloc[-1] - close.iloc[-10]) / close.iloc[-10] * 100
                features['price_change_20'] = (close.iloc[-1] - close.iloc[-20]) / close.iloc[-20] * 100

                # Volatility
                atr = (high - low).rolling(14).mean().iloc[-1]
                features['atr_normalized'] = atr / close.iloc[-1] * 100

                # Candle pattern
                last_candle = df_m15.iloc[-1]
                body = abs(last_candle['Close'] - last_candle['Open'])
                wick = last_candle['High'] - last_candle['Low']
                features['body_ratio'] = body / wick if wick > 0 else 0

                # Volume ratio
                if volume.sum() > 0:
                    vol_ma = volume.rolling(20).mean().iloc[-1]
                    features['volume_ratio'] = volume.iloc[-1] / vol_ma if vol_ma > 0 else 1
                else:
                    features['volume_ratio'] = 1.0

                # Bollinger Band position
                sma20 = close.rolling(20).mean().iloc[-1]
                std20 = close.rolling(20).std().iloc[-1]
                if std20 > 0:
                    features['bb_position'] = (close.iloc[-1] - sma20) / std20
                else:
                    features['bb_position'] = 0

            # Fitur dari data H1
            if len(df_h1) >= 20:
                close_h1 = df_h1['Close']
                features['h1_trend_strength'] = abs(
                    (close_h1.iloc[-1] - close_h1.iloc[-20]) / close_h1.iloc[-20] * 100
                )

            # Time features
            now = datetime.now()
            features['hour_of_day'] = now.hour
            features['day_of_week'] = now.weekday()

            # Trading session
            hour = now.hour
            if 8 <= hour < 16:
                features['session'] = 1  # London/EU
            elif 13 <= hour < 21:
                features['session'] = 2  # NY
            elif 0 <= hour < 8:
                features['session'] = 3  # Asian
            else:
                features['session'] = 0

        except Exception as e:
            logger.error(f"❌ Error ekstraksi fitur: {e}")
            # Return default features
            for key in ['trend_score', 'momentum_score', 'smc_score', 'volume_score',
                        'risk_reward', 'is_buy', 'adx', 'rsi', 'bos', 'choch',
                        'liquidity_grab', 'price_change_5', 'price_change_10',
                        'price_change_20', 'atr_normalized', 'body_ratio',
                        'volume_ratio', 'bb_position', 'h1_trend_strength',
                        'hour_of_day', 'day_of_week', 'session']:
                if key not in features:
                    features[key] = 0

        return features


class AIModel:
    """Model AI utama untuk filtering dan prediksi"""

    def __init__(self, pair: str):
        self.pair = pair
        self.model = None
        self.scaler = StandardScaler()
        self.feature_names = None
        self.is_trained = False
        self.last_retrain = None
        self.metrics = {}
        self.model_path = os.path.join(MODELS_DIR, f"model_{pair}.pkl")
        self.scaler_path = os.path.join(MODELS_DIR, f"scaler_{pair}.pkl")
        self.feature_path = os.path.join(MODELS_DIR, f"features_{pair}.pkl")

        # Load model jika ada
        self._load_model()

    def _build_model(self):
        """Buat model ML"""
        if XGB_AVAILABLE:
            return xgb.XGBClassifier(
                n_estimators=100,
                max_depth=4,
                learning_rate=0.1,
                subsample=0.8,
                colsample_bytree=0.8,
                use_label_encoder=False,
                eval_metric='logloss',
                random_state=42,
                n_jobs=-1
            )
        else:
            return GradientBoostingClassifier(
                n_estimators=100,
                max_depth=4,
                learning_rate=0.1,
                random_state=42
            )

    def train(self, trade_history: List[Dict]) -> bool:
        """Train model dari histori trade"""
        try:
            if len(trade_history) < MIN_TRAINING_SAMPLES:
                logger.warning(
                    f"⚠️ Data training {self.pair} kurang: "
                    f"{len(trade_history)}/{MIN_TRAINING_SAMPLES}"
                )
                return False

            # Prepare data
            X_data = []
            y_data = []

            for trade in trade_history:
                features = self._extract_features_from_history(trade)
                if features:
                    X_data.append(list(features.values()))
                    # Label: 1 = trade berhasil (profit), 0 = tidak
                    y_data.append(1 if trade.get('profit', 0) > 0 else 0)

            if len(X_data) < MIN_TRAINING_SAMPLES // 2:
                return False

            X = np.array(X_data)
            y = np.array(y_data)

            # Split data
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=y
            )

            # Scale features
            X_train_scaled = self.scaler.fit_transform(X_train)
            X_test_scaled = self.scaler.transform(X_test)

            # Train model
            self.model = self._build_model()
            self.model.fit(X_train_scaled, y_train)

            # Evaluasi
            y_pred = self.model.predict(X_test_scaled)
            self.metrics = {
                'accuracy': accuracy_score(y_test, y_pred),
                'precision': precision_score(y_test, y_pred, zero_division=0),
                'recall': recall_score(y_test, y_pred, zero_division=0),
                'f1': f1_score(y_test, y_pred, zero_division=0),
                'training_samples': len(X_data)
            }

            self.is_trained = True
            self.last_retrain = datetime.now()

            # Simpan model
            self._save_model()

            logger.info(
                f"✅ Model {self.pair} berhasil ditraining - "
                f"Accuracy: {self.metrics['accuracy']:.2%} | "
                f"Samples: {len(X_data)}"
            )

            return True

        except Exception as e:
            logger.error(f"❌ Error training model {self.pair}: {e}")
            return False

    def _extract_features_from_history(self, trade: Dict) -> Optional[Dict]:
        """
        Ekstrak fitur dari data histori trade.
        HARUS sama persis dengan FeatureExtractor.extract_features (22 fitur).
        """
        try:
            hour = trade.get('hour', 12)
            if 8 <= hour < 16:
                session = 1
            elif 13 <= hour < 21:
                session = 2
            elif 0 <= hour < 8:
                session = 3
            else:
                session = 0

            return {
                # Dari sinyal (sama dengan extract_features)
                'trend_score':      trade.get('trend_score', 50),
                'momentum_score':   trade.get('momentum_score', 50),
                'smc_score':        trade.get('smc_score', 50),
                'volume_score':     trade.get('volume_score', 50),
                'risk_reward':      trade.get('risk_reward', 2),
                'is_buy':           1 if trade.get('trade_type') == 'BUY' else 0,
                # Dari detail sinyal
                'adx':              trade.get('adx', 25),
                'rsi':              trade.get('rsi', 50),
                'bos':              trade.get('bos', 0),
                'choch':            trade.get('choch', 0),
                'liquidity_grab':   trade.get('liquidity_grab', 0),
                # Price action (default neutral)
                'price_change_5':   trade.get('price_change_5', 0),
                'price_change_10':  trade.get('price_change_10', 0),
                'price_change_20':  trade.get('price_change_20', 0),
                'atr_normalized':   trade.get('atr_normalized', 0.1),
                'body_ratio':       trade.get('body_ratio', 0.5),
                'volume_ratio':     trade.get('volume_ratio', 1.0),
                'bb_position':      trade.get('bb_position', 0),
                'h1_trend_strength': trade.get('h1_trend_strength', 0),
                # Waktu
                'hour_of_day':      hour,
                'day_of_week':      trade.get('day', 2),
                'session':          session,
            }
        except Exception:
            return None

    def predict(
        self,
        signal: SignalResult,
        df_m15: pd.DataFrame,
        df_h1: pd.DataFrame
    ) -> Tuple[float, float]:
        """
        Prediksi probabilitas sukses sinyal
        Returns: (confidence_score, ai_multiplier)
        """
        try:
            if not self.is_trained or self.model is None:
                # Gunakan rule-based scoring jika belum ditraining
                return self._rule_based_score(signal), 1.0

            # Ekstrak fitur
            extractor = FeatureExtractor()
            features = extractor.extract_features(signal, df_m15, df_h1)

            X = np.array([list(features.values())])

            # Handle feature mismatch
            if self.feature_names:
                X_aligned = self._align_features(features)
                if X_aligned is None:
                    return self._rule_based_score(signal), 1.0
                X = np.array([X_aligned])

            X_scaled = self.scaler.transform(X)

            # Prediksi probabilitas
            proba = self.model.predict_proba(X_scaled)[0]
            win_probability = proba[1]  # Probabilitas win

            # Konversi ke confidence score (0-100)
            ai_confidence = win_probability * 100

            # Gabungkan dengan skor teknikal
            technical_score = signal.confidence_score
            final_score = (technical_score * 0.5) + (ai_confidence * 0.5)

            # AI multiplier berdasarkan konsistensi
            ai_multiplier = 1.0 + (win_probability - 0.5) * 0.4

            return round(final_score, 2), round(ai_multiplier, 2)

        except Exception as e:
            logger.error(f"❌ Error prediksi AI {self.pair}: {e}")
            return self._rule_based_score(signal), 1.0

    def _rule_based_score(self, signal: SignalResult) -> float:
        """Skor berbasis aturan ketika model belum ditraining"""
        score = signal.confidence_score

        # Bonus untuk kondisi ideal
        if signal.risk_reward >= 3:
            score *= 1.1
        if signal.smc_score > 70:
            score *= 1.05
        if signal.volume_score > 70:
            score *= 1.05

        # Penalty
        if signal.risk_reward < 2:
            score *= 0.8

        return min(100, round(score, 2))

    def _align_features(self, features: Dict) -> Optional[List]:
        """Selaraskan fitur dengan urutan training"""
        if not self.feature_names:
            return list(features.values())

        aligned = []
        for name in self.feature_names:
            aligned.append(features.get(name, 0))
        return aligned

    def needs_retraining(self) -> bool:
        """Cek apakah model perlu diretrain"""
        if not self.is_trained:
            return True

        if self.last_retrain is None:
            return True

        hours_since = (datetime.now() - self.last_retrain).total_seconds() / 3600
        return hours_since >= RETRAIN_INTERVAL_HOURS

    def _save_model(self):
        """Simpan model ke disk"""
        try:
            joblib.dump(self.model, self.model_path)
            joblib.dump(self.scaler, self.scaler_path)
            if self.feature_names:
                joblib.dump(self.feature_names, self.feature_path)
            logger.info(f"💾 Model {self.pair} disimpan")
        except Exception as e:
            logger.error(f"❌ Error menyimpan model: {e}")

    def _load_model(self):
        """Load model dari disk"""
        try:
            if os.path.exists(self.model_path) and os.path.exists(self.scaler_path):
                self.model = joblib.load(self.model_path)
                self.scaler = joblib.load(self.scaler_path)
                if os.path.exists(self.feature_path):
                    self.feature_names = joblib.load(self.feature_path)
                self.is_trained = True
                logger.info(f"✅ Model {self.pair} dimuat dari disk")
        except Exception as e:
            logger.warning(f"⚠️ Gagal load model {self.pair}: {e}")
            self.is_trained = False

    def get_status(self) -> Dict:
        """Dapatkan status model"""
        return {
            "pair": self.pair,
            "is_trained": self.is_trained,
            "last_retrain": self.last_retrain.isoformat() if self.last_retrain else None,
            "accuracy": self.metrics.get('accuracy', 0),
            "precision": self.metrics.get('precision', 0),
            "recall": self.metrics.get('recall', 0),
            "f1": self.metrics.get('f1', 0),
            "training_samples": self.metrics.get('training_samples', 0)
        }


class AIModelManager:
    """Manager untuk semua model AI"""

    def __init__(self):
        self.models: Dict[str, AIModel] = {}
        self._initialize_models()

    def _initialize_models(self):
        """Inisialisasi model untuk setiap pair"""
        for pair in TRADING_PAIRS:
            self.models[pair] = AIModel(pair)
            logger.info(f"🤖 Model AI {pair} siap (trained: {self.models[pair].is_trained})")

    def get_model(self, pair: str) -> Optional[AIModel]:
        """Dapatkan model untuk pair tertentu"""
        return self.models.get(pair)

    def predict_signal(
        self,
        signal: SignalResult,
        df_m15: pd.DataFrame,
        df_h1: pd.DataFrame
    ) -> Tuple[float, str]:
        """
        Prediksi dan filter sinyal menggunakan AI
        Returns: (final_confidence, recommendation)
        """
        if signal.signal_type == "NONE":
            return 0, "NO_SIGNAL"

        model = self.get_model(signal.pair)
        if model is None:
            return signal.confidence_score, "TECHNICAL_ONLY"

        ai_confidence, multiplier = model.predict(signal, df_m15, df_h1)

        # Tentukan rekomendasi
        if ai_confidence >= 80:
            recommendation = "STRONG_ENTRY"
        elif ai_confidence >= 65:
            recommendation = "ENTRY"
        elif ai_confidence >= AI_SKIP_CONFIDENCE:
            recommendation = "WEAK_ENTRY"
        else:
            recommendation = "SKIP"

        return ai_confidence, recommendation
    def predict_probability(
        self,
        signal,
        df_m15,
        df_h1
    ) -> float:
        """
        Kembalikan probabilitas (0.0–1.0) untuk digunakan di signal_generator_v2.
        Returns 0.0 jika model belum dilatih (sinyal tetap diproses via confidence skor).
        """
        if signal.signal_type == "NONE":
            return 0.0
        model = self.get_model(signal.pair)
        if model is None:
            return 0.0  # Belum ada model – skip AI filter
        try:
            ai_conf, _ = model.predict(signal, df_m15, df_h1)
            return ai_conf / 100.0  # Convert 0-100 → 0.0-1.0
        except Exception:
            return 0.0

    def train_all_models(self, trade_histories: Dict[str, List[Dict]]) -> Dict[str, bool]:
        """Train semua model"""
        results = {}
        for pair, history in trade_histories.items():
            if pair in self.models:
                success = self.models[pair].train(history)
                results[pair] = success

                # Simpan metrik ke database
                if success:
                    try:
                        from database import db_manager
                        db_manager.save_ai_metrics({
                            "pair": pair,
                            "model_version": "v1.0",
                            **self.models[pair].metrics
                        })
                    except Exception as e:
                        logger.error(f"❌ Gagal simpan metrik: {e}")

        return results

    def train_pair_model(self, pair: str, trade_history: List[Dict]) -> bool:
        """Train model untuk pair tertentu"""
        if pair not in self.models:
            return False
        return self.models[pair].train(trade_history)

    def get_all_status(self) -> List[Dict]:
        """Dapatkan status semua model"""
        return [model.get_status() for model in self.models.values()]

    def auto_retrain_if_needed(self, db_manager):
        """Auto retrain model jika diperlukan"""
        for pair, model in self.models.items():
            if model.needs_retraining():
                logger.info(f"🔄 Retrain model {pair}...")

                # Ambil data dari database
                trade_history_raw = db_manager.get_closed_trades_for_training(pair)

                if len(trade_history_raw) >= MIN_TRAINING_SAMPLES:
                    trade_history = [
                        {
                            'confidence_score': t.confidence_score or 50,
                            'trade_type': t.trade_type,
                            'profit': t.profit or 0,
                            'lot_size': t.lot_size,
                            'hour': t.open_time.hour if t.open_time else 12,
                            'day': t.open_time.weekday() if t.open_time else 2,
                        }
                        for t in trade_history_raw
                    ]
                    model.train(trade_history)
                else:
                    logger.info(f"⚠️ Data belum cukup untuk retrain {pair}: {len(trade_history_raw)} trades")


# Singleton
ai_manager = AIModelManager()
