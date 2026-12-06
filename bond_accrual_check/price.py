from datetime import date
from decimal import Decimal
from typing import List, Tuple

from .calc import HUNDRED
from .model import THIRTY_360, Trade


def cash_flows(t: Trade, coupons: List[date], settle: date) -> List[Decimal]:
    per = t.coupon_rate / t.frequency
    later = [d for d in coupons if d > settle]
    return [per + (HUNDRED if i == len(later) - 1 else Decimal(0)) for i in range(len(later))]


def fraction(t: Trade, prev: date, nxt: date, settle: date, days: int) -> Decimal:
    if t.day_count in THIRTY_360:
        s = Decimal(360 // t.frequency)
        return (s - days) / s
    return Decimal((nxt - settle).days) / Decimal((nxt - prev).days)


def street_dirty(flows: List[Decimal], y: Decimal, f: int, w: Decimal) -> Decimal:
    if len(flows) == 1:
        return flows[0] / (1 + w * y / f)
    base = 1 + y / f
    return sum((cf / base ** (k + w) for k, cf in enumerate(flows)), Decimal(0))


def treasury_dirty(flows: List[Decimal], y: Decimal, f: int, w: Decimal) -> Decimal:
    base = 1 + y / f
    later = sum((cf / base ** k for k, cf in enumerate(flows) if k > 0), Decimal(0))
    return (flows[0] + later) / (1 + w * y / f)


def durations(flows: List[Decimal], y: Decimal, f: int, w: Decimal) -> Tuple[Decimal, Decimal]:
    if len(flows) == 1:
        mac = w / f
        return mac, mac / (1 + w * y / f)
    base = 1 + y / f
    pvs = [cf / base ** (k + w) for k, cf in enumerate(flows)]
    dirty = sum(pvs, Decimal(0))
    mac = sum(((k + w) / f * pv for k, pv in enumerate(pvs)), Decimal(0)) / dirty
    return mac, mac / base
