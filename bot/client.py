"""
Thin REST client for the Binance Futures Testnet (USDT-M) API.

Deliberately dependency-light: only `requests` is used, so the same code
works whether or not `python-binance` is installed. All signing, timestamp,
and error-handling logic lives here so `orders.py` and `cli.py` never touch
raw HTTP.

Docs: https://binance-docs.github.io/apidocs/futures/en/
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

logger = logging.getLogger("trading_bot.client")

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"
RECV_WINDOW_MS = 5000
REQUEST_TIMEOUT_S = 10


class BinanceAPIError(Exception):
    """Raised when Binance returns a non-2xx response with an error payload."""

    def __init__(self, status_code: int, code: Optional[int], message: str):
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(f"Binance API error {status_code} (code={code}): {message}")


class BinanceNetworkError(Exception):
    """Raised on connection failures, timeouts, or DNS errors."""


class FuturesTestnetClient:
    """
    Minimal signed REST client for Binance Futures Testnet.

    Example:
        client = FuturesTestnetClient(api_key, api_secret)
        resp = client.new_order(symbol="BTCUSDT", side="BUY", type="MARKET", quantity=0.01)
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        session: Optional[requests.Session] = None,
    ):
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must both be provided.")
        self.api_key = api_key
        self.api_secret = api_secret.encode("utf-8")
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    # ---------- low-level signed request ----------

    def _sign(self, params: Dict[str, Any]) -> str:
        query = urlencode(params)
        signature = hmac.new(self.api_secret, query.encode("utf-8"), hashlib.sha256).hexdigest()
        return signature

    def _signed_request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params = dict(params or {})
        params["timestamp"] = int(time.time() * 1000)
        params.setdefault("recvWindow", RECV_WINDOW_MS)
        params["signature"] = self._sign(params)

        url = f"{self.base_url}{path}"
        logger.debug("REQUEST %s %s params=%s", method, url, {k: v for k, v in params.items() if k != "signature"})

        try:
            response = self.session.request(method, url, params=params, timeout=REQUEST_TIMEOUT_S)
        except requests.exceptions.Timeout as exc:
            logger.error("Network timeout calling %s %s: %s", method, url, exc)
            raise BinanceNetworkError(f"Request to {path} timed out after {REQUEST_TIMEOUT_S}s") from exc
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network/connection error calling %s %s: %s", method, url, exc)
            raise BinanceNetworkError(f"Could not connect to {self.base_url}: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Unexpected network error calling %s %s: %s", method, url, exc)
            raise BinanceNetworkError(str(exc)) from exc

        logger.debug("RESPONSE status=%s body=%s", response.status_code, response.text)

        try:
            payload = response.json()
        except ValueError:
            payload = {"raw": response.text}

        if not response.ok:
            code = payload.get("code") if isinstance(payload, dict) else None
            message = payload.get("msg") if isinstance(payload, dict) else None
            if not message:
                message = payload.get("raw") if isinstance(payload, dict) else str(payload)
            logger.error("Binance API error: status=%s code=%s msg=%s", response.status_code, code, message)
            raise BinanceAPIError(response.status_code, code, message or "Unknown error")

        return payload

    # ---------- public endpoints used by this app ----------

    def new_order(
        self,
        symbol: str,
        side: str,
        type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Submit a new order via POST /fapi/v1/order.

        `type` should be one of MARKET, LIMIT, STOP (mapped internally for
        STOP_LIMIT requests from the CLI layer).
        """
        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": type,
            "quantity": quantity,
        }
        if time_in_force:
            params["timeInForce"] = time_in_force
        if price is not None:
            params["price"] = price
        if stop_price is not None:
            params["stopPrice"] = stop_price

        return self._signed_request("POST", "/fapi/v1/order", params)

    def new_order_mock(
        self,
        symbol: str,
        side: str,
        type: str,
        quantity: float,
        price: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Return a synthetic 'filled order' response without any network call.

        Used only by `cli.py --mock`, so the log format and console output
        for a *successful* order can be demonstrated in environments (such
        as this build sandbox) that cannot reach testnet.binancefuture.com.
        This must NOT be used to satisfy the "real order" deliverable.
        """
        fill_price = price if price is not None else 60000.0
        response = {
            "orderId": int(time.time() * 1000) % 10_000_000,
            "symbol": symbol,
            "status": "FILLED",
            "side": side,
            "type": type,
            "executedQty": str(quantity),
            "avgPrice": f"{fill_price:.2f}",
            "mock": True,
        }
        logger.debug("MOCK REQUEST (no network call) symbol=%s side=%s type=%s qty=%s price=%s",
                     symbol, side, type, quantity, price)
        logger.debug("MOCK RESPONSE %s", response)
        return response

    def get_account(self) -> Dict[str, Any]:
        """GET /fapi/v2/account — used for a quick credential/connectivity check."""
        return self._signed_request("GET", "/fapi/v2/account", {})

    def ping(self) -> Dict[str, Any]:
        """GET /fapi/v1/ping — unsigned connectivity check."""
        url = f"{self.base_url}/fapi/v1/ping"
        try:
            response = self.session.get(url, timeout=REQUEST_TIMEOUT_S)
            response.raise_for_status()
            return {}
        except requests.exceptions.RequestException as exc:
            raise BinanceNetworkError(f"Ping to {url} failed: {exc}") from exc
