import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

from .calc import coupon_dates, surrounding
from .model import (
    CONVENTIONS, DAY_COUNTS, FREQUENCIES, MAX_BYTES, MAX_TRADES, PRINCIPAL_RULES, Doc, InputError, Trade, Yield,
)


def parse_json(text: str) -> Any:
    def bad_float(raw: str) -> Any:
        raise ValueError("fractions and exponents are not allowed")

    def bad_const(name: str) -> Any:
        raise ValueError("invalid constant " + name)

    return json.loads(text, parse_float=bad_float, parse_constant=bad_const)


def need(obj: Dict[str, Any], key: str, where: str) -> Any:
    if key not in obj:
        raise InputError(where + ": missing key " + key)
    return obj[key]


def as_obj(v: Any, where: str) -> Dict[str, Any]:
    if not isinstance(v, dict):
        raise InputError(where + " must be an object")
    return v


def as_text(v: Any, where: str) -> str:
    if not isinstance(v, str):
        raise InputError(where + " must be a string")
    return v


def as_int(v: Any, where: str, low: int, high: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise InputError(where + " must be a whole number from " + str(low) + " to " + str(high))
    return v


def as_date(v: Any, where: str) -> date:
    if not isinstance(v, str) or len(v) != 10 or v[4] != "-" or v[7] != "-":
        raise InputError(where + " is not an ISO date")
    try:
        out = date(int(v[0:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        raise InputError(where + " is not an ISO date")
    if not 1900 <= out.year <= 2100:
        raise InputError(where + " must be in the years 1900 to 2100")
    return out


def as_dec(v: Any, where: str) -> Decimal:
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise InputError(where + " must be a number or a decimal string")
    if isinstance(v, str) and (not v or v.strip() != v or "e" in v.lower() or "n" in v.lower()):
        raise InputError(where + " is not a decimal")
    try:
        out = Decimal(v)
    except InvalidOperation:
        raise InputError(where + " is not a decimal")
    if not out.is_finite() or abs(out) > 10 ** 12:
        raise InputError(where + " is out of range")
    return out


def enum(v: Any, allowed: tuple, where: str) -> str:
    if not isinstance(v, str) or v not in allowed:
        raise InputError(where + " must be one of " + ", ".join(allowed))
    return v


def opt_dec(o: Dict[str, Any], key: str, where: str) -> Optional[Decimal]:
    return None if o.get(key) is None else as_dec(o[key], where + "." + key)


def load_trade(raw: Any, where: str) -> Trade:
    o = as_obj(raw, where)
    tid = as_text(need(o, "id", where), where + ".id")
    if not tid or len(tid) > 40:
        raise InputError(where + ".id must be 1 to 40 characters")
    where = "trade " + tid
    rate = as_dec(need(o, "coupon_rate", where), where + ".coupon_rate")
    par = as_dec(need(o, "par", where), where + ".par")
    if rate < 0 or rate > 100 or par <= 0:
        raise InputError(where + ": coupon_rate must be 0 to 100 and par above 0")
    freq = as_int(need(o, "frequency", where), where + ".frequency", 1, 12)
    if freq not in FREQUENCIES:
        raise InputError(where + ".frequency must be one of 1, 2, 4, 12")
    maturity = as_date(need(o, "maturity", where), where + ".maturity")
    dated = as_date(need(o, "dated_date", where), where + ".dated_date")
    settle = as_date(need(o, "stated_settle_date", where), where + ".stated_settle_date")
    if dated >= maturity:
        raise InputError(where + ": dated_date is not before maturity")
    surrounding(coupon_dates(maturity, freq, dated), settle)
    yld = None
    if o.get("yield") is not None:
        y = as_obj(o["yield"], where + ".yield")
        yld = Yield(
            as_dec(need(y, "rate", where + ".yield"), where + ".yield.rate"),
            enum(need(y, "convention", where + ".yield"), CONVENTIONS, where + ".yield.convention"),
            opt_dec(y, "stated_clean", where + ".yield"), opt_dec(y, "stated_macaulay", where + ".yield"),
            opt_dec(y, "stated_modified", where + ".yield"),
        )
        if yld.rate <= 0:
            raise InputError(where + ".yield.rate must be above 0")
    return Trade(
        tid, rate, freq, maturity, dated,
        enum(need(o, "day_count", where), DAY_COUNTS, where + ".day_count"),
        as_date(need(o, "trade_date", where), where + ".trade_date"),
        as_int(need(o, "settle_days", where), where + ".settle_days", 0, 5),
        settle, par,
        as_int(need(o, "stated_accrued_days", where), where + ".stated_accrued_days", 0, 100000),
        as_dec(need(o, "stated_accrued", where), where + ".stated_accrued"),
        as_dec(need(o, "clean_price", where), where + ".clean_price"),
        as_dec(need(o, "stated_principal", where), where + ".stated_principal"),
        as_dec(need(o, "stated_dirty_total", where), where + ".stated_dirty_total"),
        enum(need(o, "principal_rule", where), PRINCIPAL_RULES, where + ".principal_rule"),
        yld,
    )


def load_text(path: str, text: str) -> Doc:
    try:
        data = parse_json(text)
    except ValueError:
        raise InputError("invalid JSON")
    root = as_obj(data, "top level")
    hols = need(root, "holidays", "top level")
    trades = need(root, "trades", "top level")
    if not isinstance(hols, list) or not isinstance(trades, list):
        raise InputError("holidays and trades must be lists")
    if not 1 <= len(trades) <= MAX_TRADES:
        raise InputError("trades must hold 1 to 100 trades")
    return Doc(path, {as_date(x, "holidays") for x in hols}, [load_trade(t, "trades[" + str(i) + "]") for i, t in enumerate(trades)])


def load_file(path: str) -> Doc:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")
    if len(raw) > MAX_BYTES:
        raise InputError("file is larger than 200000 bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("invalid JSON")
    return load_text(path, text)
