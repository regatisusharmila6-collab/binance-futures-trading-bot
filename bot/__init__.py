"""
Simplified Trading Bot for Binance Futures Testnet (USDT-M).

This package is split into small, single-purpose modules:

- logging_config.py : configures structured logging to file + console
- validators.py      : validates and normalizes CLI input
- client.py          : thin REST wrapper around the Binance Futures Testnet API
- orders.py          : order-placement business logic (uses client.py)
"""

__version__ = "1.0.0"
