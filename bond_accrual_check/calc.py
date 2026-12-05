import calendar
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import List, Optional, Set, Tuple

from .model import InputError

CENT = Decimal("0.01")
HUNDRED = Decimal(100)


def cents(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def places(x: Decimal, n: int, rounding: str) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-n), rounding=rounding)


def last_day(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]


def is_month_end(d: date) -> bool:
    return d.day == last_day(d.year, d.month)


def shift(d: date, months: int, month_end: bool) -> date:
    total = d.year * 12 + (d.month - 1) + months
    year, month = total // 12, total % 12 + 1
    top = last_day(year, month)
    return date(year, month, top if month_end else min(d.day, top))


def business_days_after(start: date, n: int, holidays: Set[date]) -> date:
    day, count = start, 0
    while count < n:
        day = day + timedelta(days=1)
        if day.weekday() < 5 and day not in holidays:
            count += 1
    return day


def coupon_dates(maturity: date, frequency: int, dated: date) -> List[date]:
    step = 12 // frequency
    month_end = is_month_end(maturity)
    out: List[date] = []
    k = 0
    while True:
        if k > 1200:
            raise InputError("dated_date is too far before maturity")
        d = shift(maturity, -step * k, month_end)
        if d < dated:
            break
        out.append(d)
        k += 1
    out.sort()
    if dated not in out:
        raise InputError("dated_date is not a coupon date")
    return out


def surrounding(dates: List[date], settle: date) -> Tuple[date, date]:
    if settle < dates[0]:
        raise InputError("settlement is before dated_date")
    if settle >= dates[-1]:
        raise InputError("settlement is on or after maturity")
    prev = max(d for d in dates if d <= settle)
    nxt = min(d for d in dates if d > settle)
    return prev, nxt


def thirty_360_days(d1: date, d2: date, kind: str) -> int:
    a, b = d1.day, d2.day
    if kind == "30e_360":
        a, b = min(a, 30), min(b, 30)
    else:
        if kind == "30_360_us" and is_month_end(d1) and d1.month == 2:
            if is_month_end(d2) and d2.month == 2:
                b = 30
            a = 30
        if a == 31:
            a = 30
        if b == 31 and a >= 30:
            b = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def accrued_days(kind: str, prev: date, settle: date) -> int:
    if kind in ("30_360_bond_basis", "30_360_us", "30e_360"):
        return thirty_360_days(prev, settle, kind)
    return (settle - prev).days


def accrued_per_100(kind: str, rate: Decimal, frequency: int, days: int, period_days: int) -> Decimal:
    if kind == "act_act_icma":
        return rate / frequency * days / period_days
    if kind == "act_365f":
        return rate * days / Decimal(365)
    return rate * days / Decimal(360)


def truncated(x: Decimal, n: int) -> Decimal:
    return places(x, n, ROUND_DOWN)


def variants(x: Decimal) -> List[Tuple[str, Decimal]]:
    out: List[Tuple[str, Decimal]] = []
    for n in (3, 6):
        out.append(("truncated to " + str(n) + " decimals", truncated(x, n)))
        out.append(("rounded to " + str(n) + " decimals", places(x, n, ROUND_HALF_UP)))
    return out


def opt_cents(x: Optional[Decimal]) -> str:
    return "none" if x is None else str(cents(x))


def fmt6(x: Decimal) -> str:
    return str(places(x, 6, ROUND_HALF_UP))
