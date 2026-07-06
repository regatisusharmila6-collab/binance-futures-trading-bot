"""
Input validation and normalization for order requests.

Kept separate from both the CLI (argument parsing) and the client (API
transport) so validation rules can be unit-tested in isolation and reused
if a different front-end (e.g. a REST API or UI) is added later.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_LIMIT"}
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK"}


class ValidationError(ValueError):
    """Raised when user-supplied order parameters fail validation."""


@dataclass
class OrderRequest:
    """A validated, normalized order request ready to send to the API."""

    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: str = "GTC"


def validate_symbol(symbol: str) -> str:
    if not symbol or not symbol.strip():
        raise ValidationError("Symbol must not be empty.")
    symbol = symbol.strip().upper()
    if not symbol.isalnum():
        raise ValidationError(f"Symbol '{symbol}' looks invalid (alphanumeric only, e.g. BTCUSDT).")
    return symbol


def validate_side(side: str) -> str:
    side = (side or "").strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(f"Side must be one of {sorted(VALID_SIDES)}, got '{side}'.")
    return side


def validate_order_type(order_type: str) -> str:
    order_type = (order_type or "").strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(f"Order type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'.")
    return order_type


def validate_quantity(quantity) -> float:
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be a number, got '{quantity}'.")
    if quantity <= 0:
        raise ValidationError(f"Quantity must be positive, got {quantity}.")
    return quantity


def validate_price(price, *, field_name: str = "price") -> float:
    try:
        price = float(price)
    except (TypeError, ValueError):
        raise ValidationError(f"{field_name} must be a number, got '{price}'.")
    if price <= 0:
        raise ValidationError(f"{field_name} must be positive, got {price}.")
    return price


def validate_time_in_force(tif: str) -> str:
    tif = (tif or "GTC").strip().upper()
    if tif not in VALID_TIME_IN_FORCE:
        raise ValidationError(f"time_in_force must be one of {sorted(VALID_TIME_IN_FORCE)}, got '{tif}'.")
    return tif


def build_order_request(
    symbol: str,
    side: str,
    order_type: str,
    quantity,
    price=None,
    stop_price=None,
    time_in_force: str = "GTC",
) -> OrderRequest:
    """
    Validate all raw (string/CLI) inputs and return a normalized OrderRequest.

    Raises:
        ValidationError: if any field is invalid, or if a LIMIT/STOP_LIMIT
            order is missing a required price.
    """
    symbol = validate_symbol(symbol)
    side = validate_side(side)
    order_type = validate_order_type(order_type)
    quantity = validate_quantity(quantity)
    tif = validate_time_in_force(time_in_force)

    norm_price = None
    norm_stop_price = None

    if order_type == "LIMIT":
        if price is None:
            raise ValidationError("price is required for LIMIT orders.")
        norm_price = validate_price(price)

    if order_type == "STOP_LIMIT":
        if price is None:
            raise ValidationError("price is required for STOP_LIMIT orders.")
        if stop_price is None:
            raise ValidationError("stop_price is required for STOP_LIMIT orders.")
        norm_price = validate_price(price)
        norm_stop_price = validate_price(stop_price, field_name="stop_price")

    return OrderRequest(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=norm_price,
        stop_price=norm_stop_price,
        time_in_force=tif,
    )
