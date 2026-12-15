"""The bot's only door to Alpaca. Paper only. Everything the bot asks the broker goes through here,
so the tests can swap in a fake broker with the same methods."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
OPEN_STATUSES = {"new", "accepted", "pending_new", "accepted_for_bidding", "held", "partially_filled",
                 "pending_replace", "calculated", "stopped"}


def _f(x):
    return None if x is None else float(x)


def _status(o) -> str:
    s = o.status
    return getattr(s, "value", str(s)).lower()


def order_dict(o) -> dict:
    return {"id": str(o.id), "client_order_id": o.client_order_id, "symbol": o.symbol,
            "side": getattr(o.side, "value", str(o.side)).lower(), "qty": _f(o.qty),
            "type": getattr(o.order_type or o.type, "value", str(o.order_type or o.type)).lower(),
            "tif": getattr(o.time_in_force, "value", str(o.time_in_force)).lower(),
            "limit_price": _f(o.limit_price), "stop_price": _f(o.stop_price), "status": _status(o),
            "filled_qty": _f(o.filled_qty) or 0.0, "filled_avg_price": _f(o.filled_avg_price),
            "submitted_at": str(o.submitted_at) if o.submitted_at else None,
            "filled_at": str(o.filled_at) if o.filled_at else None}


class AlpacaBroker:
    def __init__(self):
        from .keys import trading_client
        self.c = trading_client()

    # -- reads
    def account(self) -> dict:
        a = self.c.get_account()
        return {"status": getattr(a.status, "value", str(a.status)), "equity": float(a.equity), "cash": float(a.cash),
                "buying_power": float(a.buying_power), "multiplier": float(a.multiplier),
                "last_equity": float(a.last_equity), "currency": a.currency,
                "daytrading_buying_power": _f(a.daytrading_buying_power),
                "regt_buying_power": _f(a.regt_buying_power), "trading_blocked": bool(a.trading_blocked)}

    def positions(self) -> dict[str, float]:
        return {p.symbol: float(p.qty) for p in self.c.get_all_positions()}

    def position_rows(self) -> list[dict]:
        return [{"symbol": p.symbol, "qty": float(p.qty), "avg_entry_price": float(p.avg_entry_price),
                 "market_value": float(p.market_value), "current_price": _f(p.current_price),
                 "unrealized_pl": float(p.unrealized_pl)} for p in self.c.get_all_positions()]

    def open_orders(self) -> list[dict]:
        from alpaca.trading.requests import GetOrdersRequest
        from alpaca.trading.enums import QueryOrderStatus
        return [order_dict(o) for o in self.c.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500))]

    def orders_since(self, after: datetime) -> list[dict]:
        from alpaca.trading.requests import GetOrdersRequest
        from alpaca.trading.enums import QueryOrderStatus
        return [order_dict(o) for o in self.c.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, after=after, limit=500))]

    def order_by_client_id(self, cid: str) -> dict | None:
        from alpaca.common.exceptions import APIError
        try:
            return order_dict(self.c.get_order_by_client_id(cid))
        except APIError as e:
            if getattr(e, "status_code", None) == 404 or "not found" in str(e).lower():
                return None
            raise

    def order_by_id(self, oid: str) -> dict | None:
        from alpaca.common.exceptions import APIError
        try:
            return order_dict(self.c.get_order_by_id(oid))
        except APIError as e:
            if getattr(e, "status_code", None) == 404 or "not found" in str(e).lower():
                return None
            raise

    def calendar(self, start: date, end: date) -> list[dict]:
        """Trading sessions from Alpaca: date, open and close as New York datetimes."""
        from alpaca.trading.requests import GetCalendarRequest
        out = []
        for c in self.c.get_calendar(GetCalendarRequest(start=start, end=end)):
            o, cl = c.open, c.close
            o = o.replace(tzinfo=NY) if o.tzinfo is None else o.astimezone(NY)
            cl = cl.replace(tzinfo=NY) if cl.tzinfo is None else cl.astimezone(NY)
            out.append({"date": c.date, "open": o, "close": cl})
        return out

    # -- writes
    def submit_opg(self, symbol: str, qty: int, side: str, cid: str) -> dict:
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        o = self.c.submit_order(MarketOrderRequest(symbol=symbol, qty=int(qty), client_order_id=cid,
                                                   side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
                                                   time_in_force=TimeInForce.OPG))
        return order_dict(o)

    def submit_stop(self, symbol: str, qty: int, stop: float, cid: str) -> dict:
        from alpaca.trading.requests import StopOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        o = self.c.submit_order(StopOrderRequest(symbol=symbol, qty=int(qty), side=OrderSide.SELL, stop_price=round(stop, 2),
                                                 time_in_force=TimeInForce.GTC, client_order_id=cid))
        return order_dict(o)

    def submit_limit_day(self, symbol: str, qty: int, side: str, limit: float, cid: str) -> dict:
        from alpaca.trading.requests import LimitOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        o = self.c.submit_order(LimitOrderRequest(symbol=symbol, qty=int(qty), limit_price=round(limit, 2), client_order_id=cid,
                                                  side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
                                                  time_in_force=TimeInForce.DAY))
        return order_dict(o)

    def cancel(self, order_id: str) -> None:
        self.c.cancel_order_by_id(order_id)


def is_buying_power_error(e: Exception) -> bool:
    t = str(e).lower()
    return "buying power" in t or "insufficient" in t
