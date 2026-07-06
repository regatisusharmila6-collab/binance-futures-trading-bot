# Simplified Trading Bot — Binance Futures Testnet (USDT-M)

A small, dependency-light CLI application that places MARKET, LIMIT, and
STOP_LIMIT orders on the Binance Futures Testnet, with input validation,
structured logging, and clean error handling.

## Project Structure

```
trading_bot/
  bot/
    __init__.py
    client.py         # Signed REST client for Binance Futures Testnet (requests-based)
    orders.py          # Order placement logic (maps validated requests -> client calls)
    validators.py       # Input validation / normalization (framework-agnostic)
    logging_config.py   # Central logging setup (file + console)
  cli.py               # argparse CLI entry point
  logs/
    sample_market_order.log
    sample_limit_order.log
  requirements.txt
  .env.example
  README.md
```

The **client layer** (`bot/client.py`) knows nothing about the CLI or
validation rules — it only signs and sends HTTP requests and translates
Binance's error payloads into typed Python exceptions
(`BinanceAPIError`, `BinanceNetworkError`). The **order layer**
(`bot/orders.py`) turns a validated `OrderRequest` into the right API call
and returns a normalized `OrderResult`. The **CLI layer** (`cli.py`) only
handles argument parsing, printing, and exit codes. This separation makes
each piece independently unit-testable and reusable (e.g. behind a future
web UI) without touching the other layers.

## Setup

1. **Clone the repo and install dependencies** (Python 3.9+):

   ```bash
   git clone <your-repo-url>
   cd trading_bot
   python3 -m venv venv && source venv/bin/activate   # optional but recommended
   pip install -r requirements.txt
   ```

2. **Create a Binance Futures Testnet account and API key:**
   - Go to https://testnet.binancefuture.com and log in with a GitHub account.
   - Once logged in, go to the API Key section of the testnet site and
     generate a key/secret pair (these are testnet-only, separate from your
     real Binance account).
   - The testnet gives you a virtual USDT-M futures balance to trade with —
     no real funds are involved.

3. **Configure credentials:**

   ```bash
   cp .env.example .env
   # then edit .env and paste in your testnet API key/secret
   ```

   Credentials can also be exported directly as environment variables
   instead of using a `.env` file:

   ```bash
   export BINANCE_TESTNET_API_KEY=xxxx
   export BINANCE_TESTNET_API_SECRET=xxxx
   ```

## How to Run

### Market order

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

### Limit order

```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000
```

### Stop-limit order (bonus order type)

```bash
python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.01 \
  --price 65500 --stop-price 65400
```

### Dry run (validate + preview only, no API call)

Useful for checking your inputs before actually sending an order:

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run
```

### Mock mode (demo only — not a real order)

Returns a synthetic "FILLED" response without any network call. This exists
purely so the success-path logging/console output can be inspected in
environments without network access to Binance (this is how
`logs/sample_market_order.log` and `logs/sample_limit_order.log` in this
repo were produced). **It does not count as placing a real testnet order —
run the commands above without `--mock` and with real credentials to place
actual orders.**

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --mock
```

### Other flags

| Flag | Description |
|---|---|
| `--time-in-force` | `GTC` (default) / `IOC` / `FOK`, for LIMIT and STOP_LIMIT orders |
| `--log-file` | Path to the log file (default `trading_bot.log`) |
| `--verbose` | Also print DEBUG-level logs (full request/response bodies) to the console |

Every run appends structured entries to the log file, including the
outgoing request parameters (minus the signature), the raw HTTP response,
and any errors — enabling full reconstruction of what happened.

## Example output

```
=== Order Request Summary ===
  Symbol         : BTCUSDT
  Side           : BUY
  Type           : MARKET
  Quantity       : 0.01
==============================

=== Order Response ===
  Order ID       : 5676477
  Status         : FILLED
  Executed Qty   : 0.01
  Avg Price      : 60000.00
=======================
✅ SUCCESS: order placed on Binance Futures Testnet.
```

On failure (bad input, rejected order, or network issue), the app prints a
clear `❌ FAILURE` message with the reason, and exits with a non-zero status
code (`2` for input/config errors, `1` for API/network errors), so it's
scriptable in CI or other tooling.

## Assumptions

- **Order types**: MARKET and LIMIT are the required core order types.
  STOP_LIMIT is included as the bonus third order type, mapped to Binance's
  `STOP` order type (which requires both `price` and `stopPrice`).
- **Symbols/quantities**: the app validates *shape* (non-empty, alphanumeric
  symbol; positive numeric quantity/price) but does not fetch each symbol's
  exchange-info step size / tick size / minimum notional, since that varies
  per symbol and is enforced authoritatively by Binance itself — a rejected
  order still surfaces a clear, logged error from the exchange.
- **Time in force**: defaults to `GTC` for LIMIT/STOP_LIMIT orders (not
  applicable to MARKET orders, per the Binance Futures API).
- **Credentials**: read from environment variables / `.env`, never
  hard-coded or logged. Only the query string (minus the HMAC signature) is
  logged for each request.
- **Sample logs in this repo**: `logs/sample_market_order.log` and
  `logs/sample_limit_order.log` were generated with `--mock` in a sandboxed
  build environment that has no network access to
  `testnet.binancefuture.com`. They demonstrate the exact logging format for
  a successful order. When you run this yourself with real testnet
  credentials (no `--mock`), your own `trading_bot.log` will contain genuine
  order responses from Binance — please attach that log (or the relevant
  excerpt) alongside these samples as your actual deliverable evidence.
- **Python version**: developed and tested on Python 3.12; should work on
  3.9+ since no version-specific syntax is used.

## Error handling summary

| Failure type | Where it's caught | User-facing behavior |
|---|---|---|
| Invalid CLI input (bad symbol, missing price for LIMIT, etc.) | `bot/validators.py` → `ValidationError` | Printed clearly, exit code `2`, no API call made |
| Missing/invalid credentials | `cli.py` | Printed clearly, exit code `2` |
| Binance rejects the order (bad symbol, insufficient margin, etc.) | `bot/client.py` → `BinanceAPIError` | Printed with Binance's error message, exit code `1`, logged |
| Network/timeout/DNS issue | `bot/client.py` → `BinanceNetworkError` | Printed clearly, exit code `1`, logged |
| Anything unexpected | `cli.py` top-level `except Exception` | Logged with full traceback, exit code `1` |
