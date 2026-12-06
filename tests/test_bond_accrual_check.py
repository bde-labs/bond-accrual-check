import contextlib
import io
import json
import os
import unittest
from datetime import date
from decimal import Decimal, localcontext
from typing import Any, Dict, List, Optional, Tuple

from bond_accrual_check import calc, cli
from bond_accrual_check.checks import Accrual, audit_trade, yield_values
from bond_accrual_check.load import load_text
from bond_accrual_check.model import Finding, InputError

HERE = os.path.dirname(os.path.abspath(__file__))
D = Decimal
NL = chr(10)


def sample(name: str) -> str:
    return os.path.join(HERE, "..", "samples", name)


def load_sample(name: str) -> Dict[str, Any]:
    with open(sample(name), "r", encoding="utf-8") as fh:
        return json.load(fh)


SIFMA: List[str] = load_sample("sifma_2026.json")["holidays"]


def trade(rate: str = "5.000", mat: str = "2031-07-31", dated: str = "2026-01-31", dc: str = "30_360_bond_basis",
          settle: str = "2026-11-27", td: str = "2026-11-25", par: str = "100000", clean: str = "100", **kw: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {
        "id": "t1", "coupon_rate": rate, "frequency": 2, "maturity": mat, "dated_date": dated, "day_count": dc,
        "trade_date": td, "settle_days": 1, "stated_settle_date": settle, "par": par, "stated_accrued_days": 0,
        "stated_accrued": "0", "clean_price": clean, "stated_principal": "0", "stated_dirty_total": "0", "principal_rule": "exact",
    }
    d.update(kw)
    return d


def docs(t: Dict[str, Any], hols: Optional[List[str]] = None) -> str:
    return json.dumps({"holidays": SIFMA if hols is None else hols, "trades": [t]})


def good(t: Dict[str, Any]) -> Dict[str, Any]:
    with localcontext() as ctx:
        ctx.prec = 50
        tr = load_text("m", docs(t)).trades[0]
        a = Accrual(tr)
        clean = calc.truncated(tr.clean_price, 3) if tr.principal_rule == "msrb_truncate_price_3" else tr.clean_price
        principal = calc.cents(tr.par * clean / 100)
    t["stated_accrued_days"] = a.days
    t["stated_accrued"] = str(a.total)
    t["stated_principal"] = str(principal)
    t["stated_dirty_total"] = str(principal + a.total)
    return t


def run(t: Dict[str, Any], hols: Optional[List[str]] = None) -> List[Finding]:
    doc = load_text("mem.json", docs(t, hols))
    return audit_trade(doc, doc.trades[0])


def msgs(found: List[Finding], check: str, sev: Optional[str] = None) -> List[str]:
    return [f.message for f in found if f.check == check and (sev is None or f.severity == sev)]


def acc(t: Dict[str, Any]) -> Tuple[int, str, Decimal]:
    with localcontext() as ctx:
        ctx.prec = 50
        a = Accrual(load_text("mem.json", docs(t)).trades[0])
        return a.days, calc.fmt6(a.per100), a.total


def prices(t: Dict[str, Any]) -> Tuple[str, str, str, str]:
    with localcontext() as ctx:
        ctx.prec = 50
        tr = load_text("mem.json", docs(t)).trades[0]
        street, treasury, mac, mod, _ = yield_values(tr, Accrual(tr))
        return calc.fmt6(street), calc.fmt6(treasury), calc.fmt6(mac), calc.fmt6(mod)


def note(**kw: Any) -> Dict[str, Any]:
    return trade("4.250", "2031-11-15", "2024-11-15", "act_act_icma", par="1000000", clean="100.666583",
                 **{"yield": {"rate": "4.100", "convention": "street"}}, **kw)


def d(s: str) -> date:
    return date.fromisoformat(s)


def cli_run(argv: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def bad_input(text: str) -> str:
    try:
        load_text("mem.json", text)
    except InputError as exc:
        return str(exc)
    return ""


class Settle(unittest.TestCase):
    def test_thanksgiving_week(self) -> None:
        self.assertEqual(msgs(run(good(trade())), "settle"), [])
        self.assertEqual(calc.business_days_after(d("2026-11-25"), 1, {d(x) for x in SIFMA}), d("2026-11-27"))

    def test_stated_day_before_errors(self) -> None:
        found = run(trade(settle="2026-11-26"))
        self.assertEqual(msgs(found, "settle", "error"), ["stated settlement 2026-11-26 differs from expected 2026-11-27"])

    def test_veterans_day(self) -> None:
        self.assertEqual(calc.business_days_after(d("2026-11-10"), 1, {d(x) for x in SIFMA}), d("2026-11-12"))

    def test_columbus_day_weekend(self) -> None:
        self.assertEqual(calc.business_days_after(d("2026-10-09"), 1, {d(x) for x in SIFMA}), d("2026-10-13"))

    def test_christmas_eve(self) -> None:
        self.assertEqual(calc.business_days_after(d("2026-12-24"), 1, {d(x) for x in SIFMA}), d("2026-12-28"))

    def test_good_friday_is_not_a_holiday(self) -> None:
        self.assertEqual(calc.business_days_after(d("2026-04-02"), 1, {d(x) for x in SIFMA}), d("2026-04-03"))

    def test_two_day_settlement(self) -> None:
        self.assertEqual(calc.business_days_after(d("1985-11-27"), 2, set()), d("1985-11-29"))


class Days(unittest.TestCase):
    def test_bond_basis_table(self) -> None:
        cases = [("2026-06-01", "2026-06-30", 29), ("2026-06-01", "2026-07-01", 30), ("2026-02-01", "2026-02-28", 27),
                 ("2026-02-23", "2026-03-03", 10), ("2026-05-15", "2026-06-06", 21), ("2026-04-30", "2026-05-01", 1),
                 ("2026-03-31", "2026-04-30", 30), ("2026-03-31", "2026-05-31", 60), ("1982-06-15", "1982-07-01", 16),
                 ("1982-06-15", "1982-09-01", 76)]
        for a, b, n in cases:
            self.assertEqual(calc.thirty_360_days(d(a), d(b), "30_360_bond_basis"), n, a + " " + b)

    def test_end_of_february_to_march_31(self) -> None:
        got = [calc.thirty_360_days(d("2027-02-28"), d("2027-03-31"), k) for k in ("30_360_bond_basis", "30_360_us", "30e_360")]
        self.assertEqual(got, [33, 30, 32])

    def test_leap_february_to_march_31(self) -> None:
        got = [calc.thirty_360_days(d("2028-02-29"), d("2028-03-31"), k) for k in ("30_360_bond_basis", "30_360_us", "30e_360")]
        self.assertEqual(got, [32, 30, 31])

    def test_end_of_february_to_august_31(self) -> None:
        got = [calc.thirty_360_days(d("2027-02-28"), d("2027-08-31"), k) for k in ("30_360_bond_basis", "30_360_us", "30e_360")]
        self.assertEqual(got, [183, 180, 182])

    def test_both_ends_of_february_us(self) -> None:
        self.assertEqual(calc.thirty_360_days(d("2027-02-28"), d("2028-02-29"), "30_360_us"), 360)

    def test_actual_conventions_use_calendar_days(self) -> None:
        self.assertEqual(calc.accrued_days("act_360", d("2026-05-15"), d("2026-09-10")), 118)

    def test_wrong_stated_days_errors(self) -> None:
        found = run(trade(stated_accrued_days=118))
        self.assertEqual(msgs(found, "days", "error"), ["stated accrued days 118 differ from expected 117 (30_360_bond_basis, 2026-07-31 to 2026-11-27)"])

    def test_month_end_maturity_coupon_dates(self) -> None:
        got = calc.coupon_dates(d("2031-07-31"), 2, d("2026-01-31"))
        self.assertEqual([x.isoformat() for x in got[:3]], ["2026-01-31", "2026-07-31", "2027-01-31"])
        self.assertEqual(calc.coupon_dates(d("2031-08-31"), 2, d("2026-02-28"))[:2], [d("2026-02-28"), d("2026-08-31")])

    def test_mid_month_coupon_dates(self) -> None:
        got = calc.coupon_dates(d("2031-11-15"), 4, d("2030-11-15"))
        self.assertEqual([x.isoformat() for x in got], ["2030-11-15", "2031-02-15", "2031-05-15", "2031-08-15", "2031-11-15"])


class Accrued(unittest.TestCase):
    def test_bond_basis_semiannual(self) -> None:
        self.assertEqual(acc(trade()), (117, "1.625000", D("1625.00")))
        self.assertEqual(msgs(run(good(trade())), "accrued"), [])

    def test_one_cent_off_errors(self) -> None:
        t = good(trade())
        t["stated_accrued"] = "1624.99"
        found = run(t)
        self.assertEqual(msgs(found, "accrued", "error"), ["stated accrued 1624.99 differs from expected 1625.00 (1.625000 per 100)"])

    def test_exceeds_period_coupon_warns(self) -> None:
        t = trade("6.000", "2030-08-31", "2026-02-28", settle="2027-08-30", td="2027-08-27")
        self.assertEqual(acc(t), (182, "3.033333", D("3033.33")))
        self.assertEqual(msgs(run(good(t)), "accrued", "warning"), ["accrued 3.033333 per 100 exceeds the period coupon 3.000000"])

    def test_act_act_icma_old_note(self) -> None:
        t = trade("9.50", "1995-11-15", "1985-11-15", "act_act_icma", "1985-11-29", "1985-11-27", par="1000000")
        self.assertEqual(acc(t), (14, "0.367403", D("3674.03")))

    def test_act_act_icma_note(self) -> None:
        self.assertEqual(acc(note()), (12, "0.140884", D("1408.84")))

    def test_truncated_per_100_errors_with_info(self) -> None:
        t = good(note())
        t["stated_accrued"] = "1400.00"
        found = run(t)
        self.assertEqual(len(msgs(found, "accrued", "error")), 1)
        self.assertEqual(msgs(found, "accrued", "info"), ["stated accrued equals the per-100 figure truncated to 3 decimals"])

    def test_act_365f_and_act_360(self) -> None:
        self.assertEqual(acc(trade("3.500", "2031-05-15", "2026-05-15", "act_365f", "2026-09-10", "2026-09-09"))[2], D("1131.51"))
        self.assertEqual(acc(trade("4.000", "2031-05-15", "2026-05-15", "act_360", "2026-09-10", "2026-09-09"))[2], D("1311.11"))

    def test_thirty_360_variants_on_month_end_bond(self) -> None:
        for kind, days in (("30_360_us", 15), ("30e_360", 17)):
            t = trade("5.000", "2031-08-31", "2026-02-28", kind, "2027-03-15", "2027-03-12")
            self.assertEqual(acc(t)[0], days, kind)

    def test_warning_only_for_bond_basis(self) -> None:
        t = trade("6.000", "2030-08-31", "2026-02-28", "30e_360", settle="2027-08-30", td="2027-08-27")
        self.assertEqual(msgs(run(good(t)), "accrued", "warning"), [])


class Price(unittest.TestCase):
    def test_street_clean_and_durations(self) -> None:
        self.assertEqual(prices(note()), ("100.666583", "100.665306", "4.525532", "4.434623"))

    def test_note_passes_with_stated_values(self) -> None:
        t = good(note())
        t["yield"].update({"stated_clean": "100.666583", "stated_macaulay": "4.525532", "stated_modified": "4.434623"})
        self.assertEqual(run(t), [])

    def test_dirty_total_and_principal(self) -> None:
        t = good(note())
        self.assertEqual((t["stated_principal"], t["stated_dirty_total"]), ("1006665.83", "1008074.67"))

    def test_treasury_convention_clean(self) -> None:
        t = good(note())
        t["yield"] = {"rate": "4.100", "convention": "treasury", "stated_clean": "100.665306"}
        self.assertEqual(run(t), [])

    def test_treasury_value_stated_as_street_errors_with_info(self) -> None:
        t = good(note())
        t["yield"]["stated_clean"] = "100.665306"
        found = run(t)
        self.assertEqual(len(msgs(found, "price", "error")), 1)
        self.assertEqual(msgs(found, "price", "info"), ["stated clean matches the treasury convention (100.665306)"])

    def test_wrong_clean_errors_without_info(self) -> None:
        t = good(note())
        t["yield"]["stated_clean"] = "100.7"
        found = run(t)
        self.assertEqual(len(msgs(found, "price", "error")), 1)
        self.assertEqual(msgs(found, "price", "info"), [])

    def test_wrong_durations_error(self) -> None:
        t = good(note())
        t["yield"].update({"stated_macaulay": "4.53", "stated_modified": "4.44"})
        self.assertEqual(len(msgs(run(t), "price", "error")), 2)

    def test_duration_tolerance(self) -> None:
        t = good(note())
        t["yield"].update({"stated_macaulay": "4.5256", "stated_modified": "4.4346"})
        self.assertEqual(msgs(run(t), "price", "error"), [])

    def test_treasury_example_d(self) -> None:
        t = trade("9.50", "1995-11-15", "1985-11-15", "act_act_icma", "1985-11-29", "1985-11-27", clean="99.730918", **{"yield": {"rate": "9.54", "convention": "treasury"}})
        self.assertEqual(prices(t)[:2], ("99.738573", "99.730918"))

    def test_treasury_example_a_both_conventions_agree(self) -> None:
        t = trade("8.75", "2020-05-15", "1990-05-15", "act_act_icma", "1990-05-15", "1990-05-15", **{"yield": {"rate": "8.84", "convention": "street"}})
        self.assertEqual(prices(t)[:2], ("99.057893", "99.057893"))

    def test_msrb_truncated_principal(self) -> None:
        t = good(note(principal_rule="msrb_truncate_price_3"))
        self.assertEqual(t["stated_principal"], "1006660.00")
        self.assertEqual(msgs(run(t), "price"), [])

    def test_exact_rule_rejects_truncated_principal(self) -> None:
        t = good(note())
        t["stated_principal"] = "1006660.00"
        self.assertEqual(msgs(run(t), "price", "error"), ["stated principal 1006660.00 differs from expected 1006665.83"])

    def test_dirty_total_off_errors(self) -> None:
        t = good(trade())
        t["stated_dirty_total"] = "101625.01"
        self.assertEqual(msgs(run(t), "price", "error"), ["stated dirty total 101625.01 differs from expected 101625.00 (principal + accrued)"])

    def test_no_yield_means_no_yield_checks(self) -> None:
        self.assertEqual(run(good(trade())), [])

    def test_final_coupon_period_street_uses_simple_discounting(self) -> None:
        t = good(trade("6.000", "2027-05-15", "2026-11-15", "30_360_bond_basis", settle="2027-02-15", td="2027-02-12",
                       clean="100.228395", **{"yield": {"rate": "5.000", "convention": "street",
                                                        "stated_clean": "100.228395", "stated_macaulay": "0.250000",
                                                        "stated_modified": "0.246914"}}))
        self.assertEqual(prices(t), ("100.228395", "100.228395", "0.250000", "0.246914"))
        self.assertEqual(msgs(run(t, hols=[]), "price"), [])


class BadInput(unittest.TestCase):
    def test_invalid_json(self) -> None:
        self.assertEqual(bad_input("{"), "invalid JSON")

    def test_top_level_list(self) -> None:
        self.assertEqual(bad_input("[]"), "top level must be an object")

    def test_missing_key(self) -> None:
        t = trade()
        del t["par"]
        self.assertEqual(bad_input(docs(t)), "trade t1: missing key par")

    def test_unknown_day_count(self) -> None:
        self.assertIn("day_count must be one of", bad_input(docs(trade(dc="act_act_isda"))))

    def test_settlement_after_maturity(self) -> None:
        self.assertEqual(bad_input(docs(trade(settle="2031-08-01"))), "settlement is on or after maturity")

    def test_settlement_before_dated_date(self) -> None:
        self.assertEqual(bad_input(docs(trade(settle="2026-01-30"))), "settlement is before dated_date")

    def test_dated_date_not_a_coupon_date(self) -> None:
        self.assertEqual(bad_input(docs(trade(dated="2026-03-31"))), "dated_date is not a coupon date")

    def test_unparseable_date(self) -> None:
        self.assertEqual(bad_input(docs(trade(td="2026-02-30"))), "trade t1.trade_date is not an ISO date")

    def test_bad_frequency(self) -> None:
        self.assertIn("frequency", bad_input(docs(trade(frequency=3))))

    def test_fraction_is_rejected(self) -> None:
        self.assertEqual(bad_input(docs(trade()).replace('"100000"', "100000.5", 1)), "invalid JSON")

    def test_unknown_yield_convention(self) -> None:
        self.assertIn("convention must be one of", bad_input(docs(trade(**{"yield": {"rate": "4", "convention": "ytm"}}))))

    def test_empty_trades_rejected(self) -> None:
        self.assertEqual(bad_input(json.dumps({"holidays": [], "trades": []})), "trades must hold 1 to 100 trades")


class Cli(unittest.TestCase):
    def test_valid_samples_exit_0(self) -> None:
        code, out, err = cli_run([sample("valid.json"), sample("sifma_2026.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 2, trades: 8, errors: 0, warnings: 0" + NL))

    def test_fail_sample_exits_1(self) -> None:
        code, out, err = cli_run([sample("fail.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, trades: 7, errors: 7, warnings: 1" + NL))

    def test_unknown_flag_exits_2(self) -> None:
        self.assertEqual(cli_run(["--bogus", sample("valid.json")]), (2, "", "error: expected [--json] FILE..." + NL))

    def test_no_files_exits_2(self) -> None:
        self.assertEqual(cli_run([]), (2, "", "error: expected [--json] FILE..." + NL))

    def test_missing_file_exits_2(self) -> None:
        code, out, err = cli_run([sample("valid.json"), sample("nope.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith(": cannot read the file" + NL))

    def test_json_output_parses(self) -> None:
        code, out, err = cli_run(["--json", sample("fail.json")])
        data = json.loads(out)
        self.assertEqual((code, data["errors"], data["warnings"], len(data["trades"])), (1, 7, 1, 7))

    def test_finding_line_format(self) -> None:
        out = cli_run([sample("fail.json")])[1]
        self.assertIn(sample("fail.json") + ":late-settle settle error: stated settlement 2026-11-26 differs from expected 2026-11-27" + NL, out)
        self.assertIn(sample("fail.json") + ":late-settle summary: settle=2026-11-26 expected_settle=2026-11-27 days=116 accrued=1611.11 dirty=101611.11" + NL, out)

    def test_sifma_holiday_file(self) -> None:
        self.assertEqual(len(SIFMA), 11)
        self.assertIn("2026-11-26", SIFMA)
        self.assertNotIn("2026-04-03", SIFMA)


if __name__ == "__main__":
    unittest.main()
