"""Verify SCO wiring: counts, open orders, supplier lateness, FEFO lot."""
import base64
import json
import os
import urllib.request
from collections import Counter

BASE = os.environ.get("SCO_BASE", "http://localhost:52774")
AUTH = base64.b64encode(b"superuser:SYS").decode()


def get(path):
    req = urllib.request.Request(BASE + "/api/SC/scdata/v1/" + path)
    req.add_header("Authorization", "Basic " + AUTH)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def all_records(obj):
    out, page = [], 0
    while True:
        batch = get(f"{obj}?pageSize=1000&pageIndex={page}")
        out.extend(batch)
        if len(batch) < 1000:
            return out
        page += 1


counts = {}
for obj in ("productinventories", "salesorders", "salesorderlines",
            "suppliers", "products", "billofmaterials", "demandplans",
            "locations", "purchaseorders", "supplyshipments"):
    counts[obj] = len(all_records(obj))
print(json.dumps({"counts": counts}))

orders = all_records("salesorders")
statuses = Counter(o.get("orderStatus") for o in orders)
print(json.dumps({"salesorder_statuses": dict(statuses)}))

shipments = all_records("supplyshipments")
late_req = late_com = total = 0
for s in shipments:
    delivery = s.get("actualTimeOfArrival")
    if not delivery:
        continue
    total += 1
    if s.get("requestedTimeOfArrival") and delivery > s["requestedTimeOfArrival"]:
        late_req += 1
    if s.get("committedTimeOfArrival") and delivery > s["committedTimeOfArrival"]:
        late_com += 1
print(json.dumps({"supply_shipments_delivered": total,
                  "late_vs_requested": late_req,
                  "late_vs_committed": late_com}))

lots = [l for l in all_records("productinventories")
        if l.get("productId") == "PART003" and l.get("expirationDate", "") > "2026-12-11"]
lots.sort(key=lambda l: l["expirationDate"])
print(json.dumps({"next_expiring_part003_after_2026_12_11": lots[0] if lots else None}))
