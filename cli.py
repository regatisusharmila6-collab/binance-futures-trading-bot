#!/usr/bin/env python3
"""
CLI entry point for the Simplified Trading Bot (Binance Futures Testnet).

Usage examples:

    # Market order
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

    # Limit order
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

    # Stop-limit order (bonus order type)
    python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.01 \\
        --price 65500 --stop-price 65400

    # Dry run (validates input and prints the request, does NOT call the API)
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run

Credentials are read from environment variables (or a local .env file):
    BINANCE_TESTNET_API_KEY
    BINANCE_TESTNET_API_SECRET
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from bot.client import BinanceNetworkError, FuturesTestnetClient
from bot.logging_config import setup_logging
from bot.orders import OrderResult, place_order
from bot.validators import ValidationError, build_order_request

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    # python-dotenv is optional; env vars can be set directly instead.
    pass


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Place MARKET / LIMIT / STOP_LIMIT orders on Binance Futures Testnet (USDT-M).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--symbol", required=True, help="Trading pair symbol, e.g. BTCUSDT")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL", "buy", "sell"], help="Order side")
    parser.add_argument(
        "--type",
        dest="order_type",
        required=True,
        choices=["MARKET", "LIMIT", "STOP_LIMIT", "market", "limit", "stop_limit"],
        help="Order type",
    )
    parser.add_argument("--quantity", required=True, help="Order quantity (base asset units)")
    parser.add_argument("--price", help="Limit price (required for LIMIT and STOP_LIMIT)")
    parser.add_argument("--stop-price", dest="stop_price", help="Stop trigger price (required for STOP_LIMIT)")
    parser.add_argument(
        "--time-in-force",
        dest="time_in_force",
        default="GTC",
        choices=["GTC", "IOC", "FOK", "gtc", "ioc", "fok"],
        help="Time in force for LIMIT/STOP_LIMIT orders",
    )
    parser.add_argument("--log-file", default="trading_bot.log", help="Path to the log file")
    parser.add_argument("--verbose", action="store_true", help="Print DEBUG-level logs to console too")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate input and print the request summary WITHOUT calling the API",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help=(
            "Skip the real network call and return a synthetic FILLED response. "
            "For demonstrating log format only (e.g. no network access to Binance) "
            "-- does NOT count as a real testnet order."
        ),
    )
    return parser.parse_args(argv)


def print_summary(request) -> None:
    print("\n=== Order Request Summary ===")
    print(f"  Symbol         : {request.symbol}")
    print(f"  Side           : {request.side}")
    print(f"  Type           : {request.order_type}")
    print(f"  Quantity       : {request.quantity}")
    if request.price is not None:
        print(f"  Price          : {request.price}")
    if request.stop_price is not None:
        print(f"  Stop Price     : {request.stop_price}")
    if request.order_type in ("LIMIT", "STOP_LIMIT"):
        print(f"  Time in Force  : {request.time_in_force}")
    print("==============================\n")


def print_result(result: OrderResult) -> None:
    if result.success:
        print("=== Order Response ===")
        print(f"  Order ID       : {result.order_id}")
        print(f"  Status         : {result.status}")
        print(f"  Executed Qty   : {result.executed_qty}")
        print(f"  Avg Price      : {result.avg_price}")
        print("=======================")
        print("✅ SUCCESS: order placed on Binance Futures Testnet.\n")
    else:
        print("❌ FAILURE: order was not placed.")
        print(f"  Reason: {result.error_message}\n")


def main(argv=None) -> int:
    args = parse_args(argv)
    logger = setup_logging(log_file=args.log_file, verbose=args.verbose)

    # 1. Validate input
    try:
        request = build_order_request(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            time_in_force=args.time_in_force,
        )
    except ValidationError as exc:
        logger.error("Input validation failed: %s", exc)
        print(f"❌ Invalid input: {exc}")
        return 2

    print_summary(request)

    if args.dry_run:
        logger.info("Dry run requested; skipping API call. Request=%s", request)
        print("(dry-run mode: no API call was made)\n")
        return 0

    # 2. Load credentials
    api_key = os.environ.get("BINANCE_TESTNET_API_KEY")
    api_secret = os.environ.get("BINANCE_TESTNET_API_SECRET")
    base_url = os.environ.get("BINANCE_TESTNET_BASE_URL", "https://testnet.binancefuture.com")

    if args.mock:
        # Mock mode never touches the network, so placeholder creds are fine.
        api_key = api_key or "mock-key"
        api_secret = api_secret or "mock-secret"
        logger.warning("Running in --mock mode: no real API call will be made.")

    if not api_key or not api_secret:
        logger.error("Missing API credentials in environment.")
        print(
            "❌ Missing credentials. Set BINANCE_TESTNET_API_KEY and "
            "BINANCE_TESTNET_API_SECRET (env vars or a .env file)."
        )
        return 2

    # 3. Build client and place order
    try:
        client = FuturesTestnetClient(api_key=api_key, api_secret=api_secret, base_url=base_url)
    except ValueError as exc:
        logger.error("Client init failed: %s", exc)
        print(f"❌ {exc}")
        return 2

    try:
        result = place_order(client, request, mock=args.mock)
    except BinanceNetworkError as exc:
        # place_order already catches this internally; this is a defensive
        # fallback in case of an unexpected propagation.
        logger.exception("Unhandled network error")
        print(f"❌ Network error: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001 - top-level safety net, logged with traceback
        logger.exception("Unexpected error while placing order")
        print(f"❌ Unexpected error: {exc}")
        return 1

    print_result(result)
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
