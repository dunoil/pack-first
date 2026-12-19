"""Pack First checks. Run: python3 tests.py (CSV mode, no SCO needed)."""
from datetime import date
from pack_first.data import Data

d = Data()
checks = []
def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS" if cond else "FAIL"), name)

check("120 lots", len(d.lots) == 120)
check("at-risk before 2027-01-01 is 59 lots 66280 units",
      d.at_risk()["total_lots"] == 59 and d.at_risk()["total_units"] == 66280)
lot = d.next_expiring("PART003", date(2026, 12, 7))
check("PART003 next lot 2960 exp 2027-01-11",
      int(lot["_qty"]) == 2960 and lot["_exp"] == date(2027, 1, 11))
# Strict 21 day boundary: PART004 1 Jan lot is exactly 21 days after
# 11 Dec and must be skipped, first eligible is 93 units exp 4 Jan.
lot = d.next_expiring("PART004", date(2026, 12, 11))
check("PART004 boundary skips day-21 lot, picks 93 exp 2027-01-04",
      int(lot["_qty"]) == 93 and lot["_exp"] == date(2027, 1, 4))
p = d.packable("PROD001")
check("PROD001 packable 393 binding PART004",
      p["packable"] == 393 and p["binding_part"] == "PART004")
f = d.fulfillable_orders()
check("fulfillable 240 of 520 value 19331.02",
      f["fulfillable"] == 240 and f["open_orders"] == 520
      and f["fulfillable_value"] == 19331.02)
k = d.supplier_kpi()
check("supplier delivered 1667 late 286 requested 673 committed",
      k["delivered"] == 1667 and k["late_vs_requested"] == 286
      and k["late_vs_committed"] == 673)
plan = d.basket_plan()
check("demand plan total 10970",
      sum(b["demand"] for b in plan["baskets"]) == 10970)
failed = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
raise SystemExit(1 if failed else 0)
