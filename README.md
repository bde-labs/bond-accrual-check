# bond-accrual-check

Offline recheck of synthetic bond confirmations, accrued interest, and dirty totals.

[![Checks](https://github.com/bde-labs/bond-accrual-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/bond-accrual-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own file
uvx --from git+https://github.com/bde-labs/bond-accrual-check bond-accrual-check path/to/trades.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/bond-accrual-check
bond-accrual-check path/to/trades.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/bond-accrual-check.git && cd bond-accrual-check
python3 -B -m bond_accrual_check samples/valid.json
```

The bundled sample exits 0:

```
samples/valid.json:bond-basis summary: settle=2026-11-27 days=117 accrued=1625.00 dirty=101625.00
samples/valid.json:us-30-360 summary: settle=2027-03-15 days=15 accrued=208.33 dirty=100208.33
samples/valid.json:30e-360 summary: settle=2027-03-15 days=17 accrued=236.11 dirty=100236.11
samples/valid.json:act-365f summary: settle=2026-09-10 days=118 accrued=1131.51 dirty=101131.51
samples/valid.json:act-360 summary: settle=2026-09-10 days=118 accrued=1311.11 dirty=101311.11
samples/valid.json:note-street summary: settle=2026-11-27 days=12 accrued=1408.84 dirty=1008074.67 clean_yield=100.666583 macaulay=4.525532 modified=4.434623
samples/valid.json:ust-example-d summary: settle=1985-11-29 days=14 accrued=367.40 dirty=100098.32 clean_yield=99.730918 macaulay=6.624402 modified=6.322804
files: 1, trades: 7, errors: 0, warnings: 0
```

The command is `python3 -B -m bond_accrual_check [--json] FILE...`. `--bogus`, a missing path, or no file exits 2. Exit 1 when any finding is an error. Exit 0 otherwise.

An offline engineering demo that rechecks made-up bond trade confirmations: the settlement date, the accrued-interest day count, the accrued interest to the cent, the clean and dirty totals, and optionally the price from a stated yield with Macaulay and modified duration. It reads JSON files and writes nothing.

**This is a demo on made-up bonds. It is not investment advice and not a pricing or settlement system.** The day-count convention and the fractional-period method are declared inputs. The ISDA and ICMA texts are paywalled, so 30E/360 follows the common definition (both days capped at 30), cross-checked against QuantLib during research. Odd first or last coupons, ex-coupon periods, floating-rate notes, TIPS and municipal bonds with issuer-chosen bases are out of scope.

## Run it

```
python3 -B -m bond_accrual_check [--json] FILE...
bash check
```

Each file is UTF-8 JSON, at most 200,000 bytes: `holidays` (ISO dates) and 1 to 100 `trades`. A trade has `id`, `coupon_rate` (annual percent), `frequency` (1, 2, 4 or 12), `maturity`, `dated_date` (a coupon date), `day_count`, `trade_date`, `settle_days`, `stated_settle_date`, `par`, `stated_accrued_days`, `stated_accrued`, `clean_price` (per 100), `stated_principal`, `stated_dirty_total`, `principal_rule` and an optional `yield` (`rate`, `convention`, `stated_clean`, `stated_macaulay`, `stated_modified`). Coupon dates run backward from `maturity` by whole months; a month-end maturity gives month-end coupon dates. Amounts are whole numbers or decimal strings. Output is one line per finding, `<file>:<id> <check-id> <severity>: <message>`, one `summary` line per trade, then a totals line. Exit 1 if any `error`, else 0; exit 2 with one `error:` line on stderr for invalid input.

## What it checks

- **settle** (17 CFR 240.15c6-1; FINRA 11620; MSRB G-12): trade date plus `settle_days` business days, skipping weekends and `holidays`.
- **days** (FINRA 11620(b); MSRB G-33(e); 31 CFR 356 Appendix B): days from the previous coupon date to settlement under `act_act_icma`, `30_360_bond_basis`, `30_360_us` (with the end-of-February rule), `30e_360`, `act_365f` or `act_360`.
- **accrued**: per 100, then par x per-100 / 100 rounded half-up once. A difference of a cent or more is an `error`; an `info` says when the stated figure is the per-100 value truncated or rounded to 3 or 6 decimals; a `warning` says when bond-basis accrued exceeds the period coupon.
- **price** (MSRB G-33; 31 CFR 356 Appendix B section II): principal from the clean price (the `msrb_truncate_price_3` rule truncates it to 3 decimals first), dirty total = principal + accrued, the clean price from the stated yield under the street or Treasury convention (an `info` names the other convention when it matches), and Macaulay and modified duration (computed with street discounting).

Settlement must fall after `dated_date` and before maturity. Sources: 17 CFR 240.15c6-1, FINRA Rule 11620, MSRB Rules G-12 and G-33 and 31 CFR 356 Appendix B on the agencies' sites. QuantLib, rateslib and FinancePy were used only as cross-checks; no code was copied.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/bond-accrual-check/issues) or start a [discussion](https://github.com/bde-labs/bond-accrual-check/discussions). Run `bash check` from the repository root to verify all tests offline.
