from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Optional, Set

MAX_BYTES = 200000
MAX_TRADES = 100
FREQUENCIES = (1, 2, 4, 12)
DAY_COUNTS = ("act_act_icma", "30_360_bond_basis", "30_360_us", "30e_360", "act_365f", "act_360")
THIRTY_360 = ("30_360_bond_basis", "30_360_us", "30e_360")
PRINCIPAL_RULES = ("exact", "msrb_truncate_price_3")
CONVENTIONS = ("street", "treasury")


class InputError(Exception):
    """Invalid input; the CLI exits 2."""


@dataclass
class Finding:
    trade: str
    check: str
    severity: str
    message: str


@dataclass
class Yield:
    rate: Decimal
    convention: str
    stated_clean: Optional[Decimal]
    stated_macaulay: Optional[Decimal]
    stated_modified: Optional[Decimal]


@dataclass
class Trade:
    id: str
    coupon_rate: Decimal
    frequency: int
    maturity: date
    dated: date
    day_count: str
    trade_date: date
    settle_days: int
    stated_settle: date
    par: Decimal
    stated_days: int
    stated_accrued: Decimal
    clean_price: Decimal
    stated_principal: Decimal
    stated_dirty: Decimal
    principal_rule: str
    yld: Optional[Yield]


@dataclass
class Doc:
    path: str
    holidays: Set[date]
    trades: List[Trade]
