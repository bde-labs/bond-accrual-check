from datetime import date
from decimal import Decimal, localcontext
from typing import List, Tuple

from .calc import (
    HUNDRED, accrued_days, accrued_per_100, business_days_after, cents, coupon_dates, fmt6, surrounding, truncated, variants,
)
from .model import Doc, Finding, Trade
from .price import cash_flows, durations, fraction, street_dirty, treasury_dirty

TOL_PRICE = Decimal("0.000001")
TOL_DURATION = Decimal("0.0001")


def check_settle(doc: Doc, t: Trade) -> List[Finding]:
    want = business_days_after(t.trade_date, t.settle_days, doc.holidays)
    if want != t.stated_settle:
        return [Finding(t.id, "settle", "error", "stated settlement " + str(t.stated_settle) + " differs from expected " + str(want))]
    return []


class Accrual:
    def __init__(self, t: Trade) -> None:
        coupons = coupon_dates(t.maturity, t.frequency, t.dated)
        self.coupons = coupons
        self.prev, self.next = surrounding(coupons, t.stated_settle)
        self.days = accrued_days(t.day_count, self.prev, t.stated_settle)
        period = (self.next - self.prev).days
        self.per100 = accrued_per_100(t.day_count, t.coupon_rate, t.frequency, self.days, period)
        self.total = cents(t.par * self.per100 / HUNDRED)


def check_days(t: Trade, a: Accrual) -> List[Finding]:
    if a.days != t.stated_days:
        return [Finding(t.id, "days", "error", "stated accrued days " + str(t.stated_days) + " differ from expected " + str(a.days) + " (" + t.day_count + ", " + str(a.prev) + " to " + str(t.stated_settle) + ")")]
    return []


def check_accrued(t: Trade, a: Accrual) -> List[Finding]:
    out: List[Finding] = []
    if cents(t.stated_accrued) != a.total:
        out.append(Finding(t.id, "accrued", "error", "stated accrued " + str(cents(t.stated_accrued)) + " differs from expected " + str(a.total) + " (" + fmt6(a.per100) + " per 100)"))
    if cents(t.stated_accrued) != a.total:
        for name, v in variants(a.per100):
            if cents(t.par * v / HUNDRED) == cents(t.stated_accrued):
                out.append(Finding(t.id, "accrued", "info", "stated accrued equals the per-100 figure " + name))
                break
    if t.day_count == "30_360_bond_basis" and a.per100 > t.coupon_rate / t.frequency:
        out.append(Finding(t.id, "accrued", "warning", "accrued " + fmt6(a.per100) + " per 100 exceeds the period coupon " + fmt6(t.coupon_rate / t.frequency)))
    return out


def check_price(t: Trade, a: Accrual) -> List[Finding]:
    out: List[Finding] = []
    clean = truncated(t.clean_price, 3) if t.principal_rule == "msrb_truncate_price_3" else t.clean_price
    principal = cents(t.par * clean / HUNDRED)
    if cents(t.stated_principal) != principal:
        out.append(Finding(t.id, "price", "error", "stated principal " + str(cents(t.stated_principal)) + " differs from expected " + str(principal)))
    dirty = principal + a.total
    if cents(t.stated_dirty) != dirty:
        out.append(Finding(t.id, "price", "error", "stated dirty total " + str(cents(t.stated_dirty)) + " differs from expected " + str(dirty) + " (principal + accrued)"))
    return out


def yield_values(t: Trade, a: Accrual) -> Tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    assert t.yld is not None
    y = t.yld.rate / HUNDRED
    flows = cash_flows(t, a.coupons, t.stated_settle)
    w = fraction(t, a.prev, a.next, t.stated_settle, a.days)
    street = street_dirty(flows, y, t.frequency, w) - a.per100
    treasury = treasury_dirty(flows, y, t.frequency, w) - a.per100
    mac, mod = durations(flows, y, t.frequency, w)
    return street, treasury, mac, mod, y


def check_yield(t: Trade, a: Accrual) -> List[Finding]:
    if t.yld is None:
        return []
    out: List[Finding] = []
    street, treasury, mac, mod, _ = yield_values(t, a)
    want, other, other_name = (street, treasury, "treasury") if t.yld.convention == "street" else (treasury, street, "street")
    stated = t.yld.stated_clean
    if stated is not None and abs(stated - want) > TOL_PRICE:
        out.append(Finding(t.id, "price", "error", "stated clean " + str(stated) + " differs from expected " + fmt6(want) + " per 100 (" + t.yld.convention + ")"))
        if abs(stated - other) <= TOL_PRICE:
            out.append(Finding(t.id, "price", "info", "stated clean matches the " + other_name + " convention (" + fmt6(other) + ")"))
    for label, got, exp in (("Macaulay", t.yld.stated_macaulay, mac), ("modified", t.yld.stated_modified, mod)):
        if got is not None and abs(got - exp) > TOL_DURATION:
            out.append(Finding(t.id, "price", "error", "stated " + label + " duration " + str(got) + " differs from expected " + fmt6(exp)))
    return out


def audit_trade(doc: Doc, t: Trade) -> List[Finding]:
    with localcontext() as ctx:
        ctx.prec = 50
        a = Accrual(t)
        return check_settle(doc, t) + check_days(t, a) + check_accrued(t, a) + check_price(t, a) + check_yield(t, a)


def summary(doc: Doc, t: Trade) -> str:
    with localcontext() as ctx:
        ctx.prec = 50
        a = Accrual(t)
        expected_settle = business_days_after(t.trade_date, t.settle_days, doc.holidays)
        clean = truncated(t.clean_price, 3) if t.principal_rule == "msrb_truncate_price_3" else t.clean_price
        text = "settle=" + str(t.stated_settle)
        if expected_settle != t.stated_settle:
            text += " expected_settle=" + str(expected_settle)
        text += " days=" + str(a.days) + " accrued=" + str(a.total) + " dirty=" + str(cents(t.par * clean / HUNDRED) + a.total)
        if t.yld is not None:
            street, treasury, mac, mod, _ = yield_values(t, a)
            text += " clean_yield=" + fmt6(street if t.yld.convention == "street" else treasury) + " macaulay=" + fmt6(mac) + " modified=" + fmt6(mod)
        return text
