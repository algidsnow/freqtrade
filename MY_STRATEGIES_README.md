# My Freqtrade Strategies

Custom trading strategies và configurations cho Freqtrade bot.

## 📁 Structure

```
user_data/
├── strategies/
│   ├── CryptoFuturesStrategy.py  # Multi-timeframe 1H/4H/1D strategy
│   └── SampleStrategy.py         # Default sample
├── docs/
│   ├── crypto_futures_bot_guide.md
│   └── crypto_futures_rule_engine.md
└── notebooks/                     # Analysis notebooks
```

## 🎯 Strategies

### CryptoFuturesStrategy
- **Timeframe**: 1H (với 4H và 1D informative)
- **Trading Mode**: Futures (Long + Short)
- **Features**:
  - Multi-timeframe analysis (1D/4H/1H)
  - Scoring system (cần 3/7 điểm để entry)
  - Dynamic ATR-based stops
  - Pattern recognition (Engulfing, Breakouts)
  - Volume confirmation

### Indicators Used
- EMA: 9, 21, 50, 200
- RSI: 14
- MACD: 12/26/9
- ADX: 14
- ATR: 14
- Bollinger Bands: 20,2

## 🚀 Quick Start

### 1. Setup
```bash
# Clone repository
git clone <your-repo-url>
cd freqtrade

# Setup virtual environment
python -m venv .venv
.\.venv\Scripts\activate

# Install dependencies
pip install -e .
```

### 2. Download Data
```bash
# Futures data
freqtrade download-data --exchange binance \
  --pairs BTC/USDT:USDT ETH/USDT:USDT \
  --timeframes 1h 4h 1d \
  --days 1000 \
  --trading-mode futures
```

### 3. Backtest
```bash
freqtrade backtesting \
  --strategy CryptoFuturesStrategy \
  --timerange 20230701- \
  --timeframe 1h
```

## 📊 Backtest Results (Latest)

**Period**: 2023-07-01 to 2026-02-03 (948 days)
- **Total Trades**: 481
- **Win Rate**: 50.1%
- **ROI Exits**: 240 trades (+2.83% avg)

## ⚙️ Configuration

Copy `config.example.json` và rename thành `config.json`:
```json
{
  "trading_mode": "futures",
  "margin_mode": "isolated",
  "max_open_trades": 3,
  "stake_amount": "unlimited"
}
```

⚠️ **Lưu ý**: Không commit file `config.json` (có API keys)

## 🔐 Security

- **Không commit**: API keys, passwords, config files
- **Sử dụng**: Environment variables cho sensitive data
- **Enabled**: 2FA trên exchange accounts

## 📚 Resources

- [Freqtrade Docs](https://www.freqtrade.io/)
- [Strategy Guide](user_data/docs/crypto_futures_bot_guide.md)
- [Rule Engine](user_data/docs/crypto_futures_rule_engine.md)

## 📝 Todo

- [ ] Optimize stop loss (từ -10% xuống -5%)
- [ ] Tăng minimum score lên 4-5
- [ ] Add market condition filter (avoid sideways)
- [ ] Implement trailing stop
- [ ] Add more pairs (BNB, SOL, etc.)

## 📄 License

MIT License - Free to use and modify

## 🤝 Contributing

Pull requests welcome! Để contribute:
1. Fork repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add some feature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request
