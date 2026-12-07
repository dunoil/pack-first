"""Verify Pack First against the anchor numbers from 28 Nov 2026.

Run from pack-first/:  PYTHONPATH=~/.local/lib/python3.12/site-packages python3 scripts/verify.py
Exits non-zero on any mismatch. Uses the API through FastAPI TestClient,
so it also proves the routes work end to end.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from pack_first.app import app  # noqa: E402
from pack_first.data import Data  # noqa: E402

client = TestClient(app)
d = Data()

# Anchor numbers, verified 28 Nov 2026, re-verified 7 Dec 2026.
assert len(d.lots) == 120, len(d.lots)
assert int(sum(lot["_qty"] for lot in d.lots)) == 122783
risk = d.at_risk()
assert (risk["total_lots"], risk["total_units"]) == (59, 66280), risk
assert d.at_risk().__class__ is dict
expired = [lot for lot in d.lots if lot["_exp"].isoformat() < "2026-12-11"]
assert len(expired) == 8, len(expired)
assert int(sum(float(r["Quantity"]) for r in d.demand)) == 10970
open_orders = [o for o in d.orders if o["Status"] in ("Open", "PartialShip")]
assert len(open_orders) == 520, len(open_orders)

# API smoke tests.
r = client.get("/lots/at-risk")
assert r.status_code == 200 and r.json()["total_units"] == 66280, r.text
r = client.get("/lots/next-expiring", params={"item": "PART003"})
assert r.status_code == 200, r.text
print("next-expiring PART003:", r.json())
r = client.get("/baskets/packable", params={"basket": "PROD001"})
assert r.status_code == 200 and r.json()["packable"] >= 0, r.text
print("packable PROD001:", r.json())
r = client.get("/baskets/plan")
assert r.status_code == 200 and len(r.json()["baskets"]) == 8, r.text
r = client.get("/orders/fulfillable")
assert r.status_code == 200, r.text
assert r.json()["open_orders"] == 520, r.json()
print("fulfillable orders:", r.json()["fulfillable"], "of",
      r.json()["open_orders"], "value $", r.json()["fulfillable_value"])
r = client.get("/packs/waste")
assert r.status_code == 200, r.text
r = client.get("/")
assert r.status_code == 200 and "Pack First" in r.text, r.status_code
print("ALL CHECKS PASSED")
