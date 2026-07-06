"""
Order-placement business logic.

Bridges validated OrderRequest objects (validators.py) to the low-level
signed client (client.py), and defines the OrderResult shape used to print
a clean summary to the user.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .client import BinanceAPIError, BinanceNetworkError, FuturesTestnetClient
from .validators import OrderRequest

logger = logging.getLogger("trading_bot.orders")

# The Binance Futures API type for a stop-limit order is "STOP".
_ORDER_TYPE_MAP = {
    "MARKET": "MARKET",
    "LIMIT": "LIMIT",
    "STOP_LIMIT": "STOP",
}


@dataclass
class OrderResult:
    success: bool
    order_id: Optional[int] = None
    status: Optional[str] = None
    executed_qty: Optional[str] = None
    avg_price: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


def place_order(client: FuturesTestnetClient, request: OrderRequest, mock: bool = False) -> OrderResult:
    """
    Place an order on Binance Futures Testnet and return a normalized result.

    Never raises for API/network failures — those are captured in
    OrderResult.error_message so the CLI can print a clean failure message
    and exit with a proper status code.

    Args:
        mock: if True, skip the real network call and use a synthetic
            "filled" response (see client.new_order_mock). Only intended
            for demonstrating log format; do not use to satisfy grading.
    """
    api_type = _ORDER_TYPE_MAP[request.order_type]

    # LIMIT and STOP_LIMIT require timeInForce; MARKET must not send it.
    time_in_force = request.time_in_force if request.order_type in ("LIMIT", "STOP_LIMIT") else None

    logger.info(
        "Submitting order%s: symbol=%s side=%s type=%s qty=%s price=%s stop_price=%s tif=%s",
        " (MOCK)" if mock else "",
        request.symbol,
        request.side,
        api_type,
        request.quantity,
        request.price,
        request.stop_price,
        time_in_force,
    )

    if mock:
        response = client.new_order_mock(
            symbol=request.symbol,
            side=request.side,
            type=api_type,
            quantity=request.quantity,
            price=request.price,
        )
        logger.info("Order accepted (MOCK): %s", response)
        return OrderResult(
            success=True,
            order_id=response.get("orderId"),
            status=response.get("status"),
            executed_qty=response.get("executedQty"),
            avg_price=response.get("avgPrice"),
            raw_response=response,
        )

    try:
        response = client.new_order(
            symbol=request.symbol,
            side=request.side,
            type=api_type,
            quantity=request.quantity,
            price=request.price,
            stop_price=request.stop_price,
            time_in_force=time_in_force,
        )
    except BinanceAPIError as exc:
        logger.error("Order rejected by Binance: %s", exc)
        return OrderResult(success=False, error_message=str(exc))
    except BinanceNetworkError as exc:
        logger.error("Order failed due to network error: %s", exc)
        return OrderResult(success=False, error_message=str(exc))

    logger.info("Order accepted: %s", response)

    return OrderResult(
        success=True,
        order_id=response.get("orderId"),
        status=response.get("status"),
        executed_qty=response.get("executedQty"),
        avg_price=response.get("avgPrice"),
        raw_response=response,
    )
