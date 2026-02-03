# pragma pylint: disable=missing-docstring, invalid-name, pointless-string-statement
# flake8: noqa: F401
# isort: skip_file

"""
Crypto Futures Strategy - Multi-Timeframe with Advanced Indicators
Based on crypto_futures_bot_guide.md and crypto_futures_rule_engine.md

Strategy Overview:
- HTF (4H): Trend identification with EMA 50/200
- MTF (1H): Setup validation with RSI, ADX
- LTF (5M): Entry trigger with patterns and volume confirmation
- Risk Management: Dynamic position sizing, ATR-based stops
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from pandas import DataFrame
from typing import Dict, Optional, Union, Tuple

from freqtrade.strategy import (
    IStrategy,
    Trade,
    Order,
    informative,
    DecimalParameter,
    IntParameter,
    RealParameter,
)

import talib.abstract as ta
from technical import qtpylib


class CryptoFuturesStrategy(IStrategy):
    """
    Advanced multi-timeframe strategy combining:
    - EMA trend following
    - RSI/ADX filters
    - Pattern recognition (Engulfing, Breakouts)
    - Volume confirmation
    - Dynamic risk management
    """

    INTERFACE_VERSION = 3

    # ========================================
    # STRATEGY CONFIGURATION
    # ========================================
    
    timeframe = "1h"
    can_short: bool = True  # Enable short positions for futures

    # Startup candles for indicators
    startup_candle_count: int = 400

    # ========================================
    # RISK MANAGEMENT PARAMETERS
    # ========================================
    
    # Stoploss (will be overridden by dynamic ATR-based stops)
    stoploss = -0.10  # 10% emergency stop
    
    # ROI table (will use dynamic TP based on R:R ratio)
    minimal_roi = {
        "0": 0.10,   # 10% profit
        "30": 0.05,  # 5% after 30 minutes
        "60": 0.02,  # 2% after 1 hour
    }

    # Trailing stop
    trailing_stop = False
    trailing_stop_positive = 0.02
    trailing_stop_positive_offset = 0.03
    trailing_only_offset_is_reached = True

    # Order types
    order_types = {
        "entry": "limit",
        "exit": "limit",
        "stoploss": "market",
        "stoploss_on_exchange": True,
        "stoploss_on_exchange_interval": 60,
    }

    # Order time in force
    order_time_in_force = {
        "entry": "GTC",
        "exit": "GTC"
    }

    # ========================================
    # OPTIMIZABLE PARAMETERS
    # ========================================
    
    # EMA Trend Parameters
    ema_short_period = IntParameter(20, 60, default=50, space="buy")
    ema_long_period = IntParameter(100, 250, default=200, space="buy")
    ema_signal_period = IntParameter(15, 30, default=21, space="buy")
    
    # RSI Parameters
    rsi_period = IntParameter(10, 20, default=14, space="buy")
    rsi_buy_min = IntParameter(35, 50, default=40, space="buy")
    rsi_buy_max = IntParameter(50, 65, default=55, space="buy")
    rsi_sell_min = IntParameter(45, 55, default=45, space="sell")
    rsi_sell_max = IntParameter(55, 70, default=60, space="sell")
    
    # ADX Parameters
    adx_period = IntParameter(10, 20, default=14, space="buy")
    adx_threshold = IntParameter(15, 25, default=18, space="buy")
    
    # ATR Parameters
    atr_period = IntParameter(10, 20, default=14, space="buy")
    atr_multiplier = RealParameter(1.0, 3.0, default=1.5, space="buy")
    
    # Volume Parameters
    volume_multiplier = RealParameter(1.2, 2.0, default=1.5, space="buy")

    # ========================================
    # INFORMATIVE PAIRS (Multi-Timeframe)
    # ========================================
    
    @informative('1d')
    def populate_indicators_1d(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Daily timeframe for major trend
        """
        # EMA
        dataframe['ema50'] = ta.EMA(dataframe, timeperiod=50)
        dataframe['ema200'] = ta.EMA(dataframe, timeperiod=200)
        
        # Major trend
        dataframe['super_trend'] = np.where(
            (dataframe['ema50'] > dataframe['ema200']) & 
            (dataframe['close'] > dataframe['ema50']),
            'BULLISH',
            np.where(
                (dataframe['ema50'] < dataframe['ema200']) & 
                (dataframe['close'] < dataframe['ema50']),
                'BEARISH',
                'NEUTRAL'
            )
        )
        
        return dataframe
    
    @informative('4h')
    def populate_indicators_4h(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        4H timeframe for main trend and setup validation
        """
        # EMA
        dataframe['ema21'] = ta.EMA(dataframe, timeperiod=21)
        dataframe['ema50'] = ta.EMA(dataframe, timeperiod=50)
        
        # RSI
        dataframe['rsi'] = ta.RSI(dataframe, timeperiod=14)
        
        # ADX
        dataframe['adx'] = ta.ADX(dataframe, timeperiod=14)
        
        # Trend direction
        dataframe['trend'] = np.where(
            (dataframe['ema50'] > dataframe['ema50'].shift(1)) & 
            (dataframe['close'] > dataframe['ema50']),
            'BULLISH',
            np.where(
                (dataframe['ema50'] < dataframe['ema50'].shift(1)) & 
                (dataframe['close'] < dataframe['ema50']),
                'BEARISH',
                'NEUTRAL'
            )
        )
        
        return dataframe

    # ========================================
    # INDICATOR POPULATION
    # ========================================
    
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Populate indicators for 1H timeframe (entry signals)
        """
        
        # ==================== TREND INDICATORS ====================
        
        # EMAs
        dataframe['ema9'] = ta.EMA(dataframe, timeperiod=9)
        dataframe['ema21'] = ta.EMA(dataframe, timeperiod=21)
        dataframe['ema50'] = ta.EMA(dataframe, timeperiod=self.ema_short_period.value)
        dataframe['ema200'] = ta.EMA(dataframe, timeperiod=self.ema_long_period.value)
        
        # ==================== MOMENTUM INDICATORS ====================
        
        # RSI
        dataframe['rsi'] = ta.RSI(dataframe, timeperiod=self.rsi_period.value)
        
        # MACD
        macd = ta.MACD(dataframe, fastperiod=12, slowperiod=26, signalperiod=9)
        dataframe['macd'] = macd['macd']
        dataframe['macd_signal'] = macd['macdsignal']
        dataframe['macd_hist'] = macd['macdhist']
        dataframe['macd_hist_prev'] = dataframe['macd_hist'].shift(1)
        
        # ==================== VOLATILITY INDICATORS ====================
        
        # Bollinger Bands
        bollinger = qtpylib.bollinger_bands(dataframe['close'], window=20, stds=2)
        dataframe['bb_lower'] = bollinger['lower']
        dataframe['bb_middle'] = bollinger['mid']
        dataframe['bb_upper'] = bollinger['upper']
        dataframe['bb_width'] = dataframe['bb_upper'] - dataframe['bb_lower']
        dataframe['bb_width_ma20'] = dataframe['bb_width'].rolling(20).mean()
        
        # ATR (Average True Range)
        dataframe['atr'] = ta.ATR(dataframe, timeperiod=self.atr_period.value)
        dataframe['atr_avg'] = dataframe['atr'].rolling(20).mean()
        dataframe['atr_ratio'] = dataframe['atr'] / dataframe['close']
        
        # ==================== TREND STRENGTH ====================
        
        # ADX
        dataframe['adx'] = ta.ADX(dataframe, timeperiod=self.adx_period.value)
        dataframe['plus_di'] = ta.PLUS_DI(dataframe, timeperiod=self.adx_period.value)
        dataframe['minus_di'] = ta.MINUS_DI(dataframe, timeperiod=self.adx_period.value)
        
        # ==================== VOLUME INDICATORS ====================
        
        dataframe['volume_ma20'] = dataframe['volume'].rolling(20).mean()
        dataframe['volume_ratio'] = dataframe['volume'] / dataframe['volume_ma20']
        
        # ==================== PATTERN DETECTION ====================
        
        # Candlestick patterns
        dataframe['bullish_engulfing'] = self.detect_bullish_engulfing(dataframe)
        dataframe['bearish_engulfing'] = self.detect_bearish_engulfing(dataframe)
        dataframe['breakout_long'] = self.detect_breakout_long(dataframe)
        dataframe['breakout_short'] = self.detect_breakout_short(dataframe)
        
        # ==================== MARKET CONDITIONS ====================
        
        dataframe['market_active'] = (
            (dataframe['adx'] >= self.adx_threshold.value) &
            (dataframe['atr_ratio'] >= 0.003) &
            (dataframe['bb_width'] >= dataframe['bb_width_ma20']) &
            (dataframe['volume'] >= dataframe['volume_ma20'])
        )
        
        # ==================== DISTANCE FROM EMA ====================
        
        dataframe['dist_ema21'] = abs(dataframe['close'] - dataframe['ema21']) / dataframe['ema21']
        
        return dataframe

    # ========================================
    # PATTERN DETECTION METHODS
    # ========================================
    
    def detect_bullish_engulfing(self, dataframe: DataFrame) -> pd.Series:
        """Detect bullish engulfing pattern"""
        return (
            (dataframe['close'].shift(1) < dataframe['open'].shift(1)) &  # Previous bearish
            (dataframe['close'] > dataframe['open']) &  # Current bullish
            (dataframe['close'] > dataframe['open'].shift(1)) &  # Engulf previous open
            (dataframe['open'] < dataframe['close'].shift(1))  # Engulf previous close
        )
    
    def detect_bearish_engulfing(self, dataframe: DataFrame) -> pd.Series:
        """Detect bearish engulfing pattern"""
        return (
            (dataframe['close'].shift(1) > dataframe['open'].shift(1)) &  # Previous bullish
            (dataframe['close'] < dataframe['open']) &  # Current bearish
            (dataframe['open'] > dataframe['close'].shift(1)) &  # Engulf previous close
            (dataframe['close'] < dataframe['open'].shift(1))  # Engulf previous open
        )
    
    def detect_breakout_long(self, dataframe: DataFrame) -> pd.Series:
        """Detect bullish breakout above previous high"""
        return dataframe['close'] > dataframe['high'].shift(1)
    
    def detect_breakout_short(self, dataframe: DataFrame) -> pd.Series:
        """Detect bearish breakout below previous low"""
        return dataframe['close'] < dataframe['low'].shift(1)

    # ========================================
    # ENTRY SIGNAL LOGIC (LONG)
    # ========================================
    
    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Entry logic với scoring system:
        Mỗi điều kiện = 1 điểm, cần >= 3 điểm để vào lệnh
        
        Điều kiện:
        1. Market active (ADX, ATR, Volume)
        2. HTF trend bullish (4H EMA)
        3. MTF trend bullish (1H EMA, RSI)
        4. LTF price > EMA21
        5. Pattern trigger (engulfing hoặc breakout)
        6. Volume spike hoặc MACD reversal
        7. Trend alignment (EMA9 > EMA21)
        """
        
        # ==================== LONG SCORING SYSTEM ====================
        
        # Tính điểm cho từng điều kiện
        dataframe['score_long'] = 0
        
        # 1. Market active (ADX >= threshold)
        dataframe['score_long'] += np.where(dataframe['adx'] >= self.adx_threshold.value, 1, 0)
        
        # 2. Super trend bullish (1D)
        dataframe['score_long'] += np.where(dataframe['super_trend_1d'] == 'BULLISH', 1, 0)
        
        # 3. HTF trend bullish (4H)
        dataframe['score_long'] += np.where(
            (dataframe['trend_4h'] == 'BULLISH') &
            (dataframe['rsi_4h'] >= 35) &
            (dataframe['rsi_4h'] <= 65),
            1, 0
        )
        
        # 4. LTF price above EMA21
        dataframe['score_long'] += np.where(dataframe['close'] > dataframe['ema21'], 1, 0)
        
        # 5. Pattern trigger
        dataframe['score_long'] += np.where(
            (dataframe['bullish_engulfing'] == True) |
            (dataframe['breakout_long'] == True) |
            (dataframe['close'] > dataframe['bb_upper']),  # BB breakout
            1, 0
        )
        
        # 6. Volume confirmation
        dataframe['score_long'] += np.where(
            (dataframe['volume_ratio'] >= 1.2) |
            (dataframe['macd_hist'] * dataframe['macd_hist_prev'] < 0),
            1, 0
        )
        
        # 7. Trend alignment
        dataframe['score_long'] += np.where(
            (dataframe['ema9'] > dataframe['ema21']) &
            (dataframe['rsi'] >= 35) &
            (dataframe['rsi'] <= 70),
            1, 0
        )
        
        # Entry khi score >= 3
        dataframe.loc[
            (
                (dataframe['score_long'] >= 3) &
                (dataframe['volume'] > 0)
            ),
            'enter_long'
        ] = 1
        
        # Set entry tag
        dataframe.loc[dataframe['enter_long'] == 1, 'enter_tag'] = 'long_s' + dataframe['score_long'].astype(str)

        # ==================== SHORT SCORING SYSTEM ====================
        
        # Tính điểm cho short
        dataframe['score_short'] = 0
        
        # 1. Market active
        dataframe['score_short'] += np.where(dataframe['adx'] >= self.adx_threshold.value, 1, 0)
        
        # 2. Super trend bearish (1D)
        dataframe['score_short'] += np.where(dataframe['super_trend_1d'] == 'BEARISH', 1, 0)
        
        # 3. HTF trend bearish (4H)
        dataframe['score_short'] += np.where(
            (dataframe['trend_4h'] == 'BEARISH') &
            (dataframe['rsi_4h'] >= 35) &
            (dataframe['rsi_4h'] <= 65),
            1, 0
        )
        
        # 4. LTF price below EMA21
        dataframe['score_short'] += np.where(dataframe['close'] < dataframe['ema21'], 1, 0)
        
        # 5. Pattern trigger
        dataframe['score_short'] += np.where(
            (dataframe['bearish_engulfing'] == True) |
            (dataframe['breakout_short'] == True) |
            (dataframe['close'] < dataframe['bb_lower']),  # BB breakdown
            1, 0
        )
        
        # 6. Volume confirmation
        dataframe['score_short'] += np.where(
            (dataframe['volume_ratio'] >= 1.2) |
            (dataframe['macd_hist'] * dataframe['macd_hist_prev'] < 0),
            1, 0
        )
        
        # 7. Trend alignment
        dataframe['score_short'] += np.where(
            (dataframe['ema9'] < dataframe['ema21']) &
            (dataframe['rsi'] >= 30) &
            (dataframe['rsi'] <= 65),
            1, 0
        )
        
        # Entry khi score >= 3
        dataframe.loc[
            (
                (dataframe['score_short'] >= 3) &
                (dataframe['volume'] > 0)
            ),
            'enter_short'
        ] = 1
        
        # Set entry tag
        dataframe.loc[dataframe['enter_short'] == 1, 'enter_tag'] = 'short_s' + dataframe['score_short'].astype(str)
        
        return dataframe

    # ========================================
    # EXIT SIGNAL LOGIC
    # ========================================
    
    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Exit logic:
        - RSI extreme levels
        - EMA crossover against position
        - MACD divergence
        """
        
        # ==================== LONG EXIT ====================
        
        dataframe.loc[
            (
                (
                    # RSI overbought
                    (dataframe['rsi'] > 70) |
                    
                    # EMA crossover down
                    (
                        (dataframe['ema9'] < dataframe['ema21']) &
                        (dataframe['ema9'].shift(1) >= dataframe['ema21'].shift(1))
                    ) |
                    
                    # MACD bearish cross
                    (
                        (dataframe['macd'] < dataframe['macd_signal']) &
                        (dataframe['macd'].shift(1) >= dataframe['macd_signal'].shift(1))
                    ) |
                    
                    # Price below EMA21
                    (dataframe['close'] < dataframe['ema21'])
                ) &
                (dataframe['volume'] > 0)
            ),
            ['exit_long', 'exit_tag']
        ] = (1, 'exit_long_signal')

        # ==================== SHORT EXIT ====================
        
        dataframe.loc[
            (
                (
                    # RSI oversold
                    (dataframe['rsi'] < 30) |
                    
                    # EMA crossover up
                    (
                        (dataframe['ema9'] > dataframe['ema21']) &
                        (dataframe['ema9'].shift(1) <= dataframe['ema21'].shift(1))
                    ) |
                    
                    # MACD bullish cross
                    (
                        (dataframe['macd'] > dataframe['macd_signal']) &
                        (dataframe['macd'].shift(1) <= dataframe['macd_signal'].shift(1))
                    ) |
                    
                    # Price above EMA21
                    (dataframe['close'] > dataframe['ema21'])
                ) &
                (dataframe['volume'] > 0)
            ),
            ['exit_short', 'exit_tag']
        ] = (1, 'exit_short_signal')
        
        return dataframe

    # ========================================
    # CUSTOM STOPLOSS (ATR-based)
    # ========================================
    
    def custom_stoploss(self, pair: str, trade: Trade, current_time: datetime,
                        current_rate: float, current_profit: float, **kwargs) -> float:
        """
        Dynamic stoploss based on ATR
        Stop Loss = Entry ± (ATR × Multiplier)
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        last_candle = dataframe.iloc[-1].squeeze()
        
        atr = last_candle['atr']
        atr_multiplier = self.atr_multiplier.value
        
        if trade.is_short:
            # Short: stop above entry
            sl_distance = (atr * atr_multiplier) / trade.open_rate
            return sl_distance
        else:
            # Long: stop below entry
            sl_distance = (atr * atr_multiplier) / trade.open_rate
            return -sl_distance

    # ========================================
    # CUSTOM POSITION SIZE (Risk-based)
    # ========================================
    
    def custom_stake_amount(self, pair: str, current_time: datetime, current_rate: float,
                           proposed_stake: float, min_stake: Optional[float], max_stake: float,
                           leverage: float, entry_tag: Optional[str], side: str,
                           **kwargs) -> float:
        """
        Calculate position size based on ATR and risk percentage
        Position Size = (Account Balance × Risk%) / (ATR × Multiplier)
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if len(dataframe) < 1:
            return proposed_stake
        
        last_candle = dataframe.iloc[-1].squeeze()
        atr = last_candle['atr']
        
        # Risk 1% per trade
        risk_percent = 0.01
        account_balance = self.wallets.get_total_stake_amount()
        risk_amount = account_balance * risk_percent
        
        # Calculate position size
        atr_multiplier = self.atr_multiplier.value
        position_size = risk_amount / (atr * atr_multiplier / current_rate)
        
        # Apply min/max constraints
        if position_size < min_stake:
            return min_stake
        elif position_size > max_stake:
            return max_stake
        
        return position_size

    # ========================================
    # CUSTOM LEVERAGE (Volatility-based)
    # ========================================
    
    def leverage(self, pair: str, current_time: datetime, current_rate: float,
                proposed_leverage: float, max_leverage: float, entry_tag: Optional[str],
                side: str, **kwargs) -> float:
        """
        Dynamic leverage based on volatility (ATR)
        Higher volatility = Lower leverage
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if len(dataframe) < 1:
            return 1.0
        
        last_candle = dataframe.iloc[-1].squeeze()
        atr = last_candle['atr']
        atr_avg = last_candle['atr_avg']
        
        # Calculate leverage: inverse of volatility
        # High ATR → Low leverage
        # Low ATR → High leverage
        if atr_avg > 0:
            raw_leverage = int((atr_avg / atr) * 10)
            leverage_value = max(3, min(10, raw_leverage))  # Between 3x and 10x
        else:
            leverage_value = 5.0  # Default
        
        return min(leverage_value, max_leverage)

    # ========================================
    # INFORMATION METHODS
    # ========================================
    
    def confirm_trade_entry(self, pair: str, order_type: str, amount: float, rate: float,
                           time_in_force: str, current_time: datetime, entry_tag: Optional[str],
                           side: str, **kwargs) -> bool:
        """
        Final check before entering trade
        """
        # Can add additional checks here
        # e.g., check funding rate, check if market is not too volatile, etc.
        return True

    def bot_loop_start(self, **kwargs) -> None:
        """
        Called at the start of each bot loop
        """
        # Can be used for logging, notifications, etc.
        pass
