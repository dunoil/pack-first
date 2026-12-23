"""Pack First core logic: FEFO (first-expiring, first-out) over CrunchCo data.

Data source today: the local CrunchCo CSVs shipped with
sc-developer-contest-setup (snapshot as of 11 Dec 2026). When SCO CE runs
on Duan's PC, this loader is replaced by calls to the SCO Data API
(/api/SC/scdata/v1/); the API surface in app.py does not change.

Anchor numbers, verified independently on 28 Nov 2026 and re-verified
7 Dec 2026 against the same CSVs (strict "< horizon" semantics, i.e.
"expiring by 1 Jan" means ExpirationDate strictly before 2027-01-01):
  - 120 lots, 122,783 units total
  - 8 lots already expired before the 11 Dec 2026 snapshot
  - 59 lots / 66,280 units expire before 2027-01-01
  - 111 lots expire before 2027-01-31
  - 520 open or partial store orders; demand plan 10,970 baskets
  - BOM: 39 rows, 8 baskets, zero substitute rows (all Is Alternate = NO)
"""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DATASET_DIR = (
    Path(__file__).resolve().parent.parent.parent
    / "research"
    / "downloads"
    / "sc-developer-contest-setup"
    / "dataset"
)

DEFAULT_AS_OF = date(2026, 12, 7)  # contest build start
AT_RISK_HORIZON = date(2027, 1, 1)
SKIP_WITHIN_DAYS = 21  # contest Task 2: skip lots expiring within 3 weeks


def _qty(row) -> float:
    return float(row["Quantity"])


def _exp(row) -> date:
    return date.fromisoformat(row["ExpirationDate"][:10])


class Data:
    """In-memory view of the CrunchCo CSVs."""

    def __init__(self, dataset_dir: str | Path = DEFAULT_DATASET_DIR):
        self.dir = Path(dataset_dir)
        self.lots = list(csv.DictReader(open(self.dir / "productInventory.csv")))
        self.products = {
            r["ID"]: r for r in csv.DictReader(open(self.dir / "products.csv"))
        }
        self.bom = list(csv.DictReader(open(self.dir / "BOM.csv")))
        self.demand = list(csv.DictReader(open(self.dir / "demandPlan.csv")))
        self.orders = list(csv.DictReader(open(self.dir / "salesOrders.csv")))
        self.order_lines = list(
            csv.DictReader(open(self.dir / "salesOrderLines.csv"))
        )
        self.suppliers = {r["ID"]: r["Name"] for r in csv.DictReader(open(self.dir / "suppliers.csv"))}
        self.supply_shipments = [{
            "supplierId": r["SupplierId"],
            "actualTimeOfArrival": r["DeliveryDate"],
            "requestedTimeOfArrival": r["RequestedDeliveryDate"],
            "committedTimeOfArrival": r["CommittedDeliveryDate"],
        } for r in csv.DictReader(open(self.dir / "supplyShipments.csv"))]
        for lot in self.lots:
            lot["_qty"] = _qty(lot)
            lot["_exp"] = _exp(lot)

    # -- lots ------------------------------------------------------------
    def lots_for_part(self, part_id: str) -> list:
        return sorted(
            (lot for lot in self.lots if lot["ProductId"] == part_id),
            key=lambda lot: lot["_exp"],
        )

    @staticmethod
    def is_usable(lot, as_of: date) -> bool:
        """Single shelf-life rule for every calculation: expiry strictly
        more than 21 days after the ship date (as_of)."""
        return lot["_exp"] > as_of + timedelta(days=SKIP_WITHIN_DAYS)

    def next_expiring(self, part_id: str, as_of: date = DEFAULT_AS_OF):
        """Earliest-expiring usable lot for one part.

        Skips expired lots and lots with 21 days or less left at as_of.
        Strict rule: a lot expiring exactly 21 days after as_of is
        skipped, matching the strict reading in the field. Ship date
        is the as_of the caller passes.
        """
        for lot in self.lots_for_part(part_id):
            if self.is_usable(lot, as_of):
                return lot
        return None

    def at_risk(self, horizon: date = AT_RISK_HORIZON) -> dict:
        """Lots expiring strictly before horizon, grouped per part."""
        grouped: dict[str, dict] = {}
        for lot in self.lots:
            if lot["_exp"] < horizon:
                entry = grouped.setdefault(
                    lot["ProductId"], {"part": lot["ProductId"], "lots": 0,
                                       "units": 0, "earliest_expiry": None}
                )
                entry["lots"] += 1
                entry["units"] += lot["_qty"]
                if entry["earliest_expiry"] is None or lot["_exp"] < entry["earliest_expiry"]:
                    entry["earliest_expiry"] = lot["_exp"]
        out = []
        for entry in grouped.values():
            entry["units"] = int(entry["units"])
            entry["earliest_expiry"] = entry["earliest_expiry"].isoformat()
            out.append(entry)
        return {
            "horizon": horizon.isoformat(),
            "total_lots": sum(e["lots"] for e in out),
            "total_units": sum(e["units"] for e in out),
            "parts": sorted(out, key=lambda e: -e["units"]),
        }

    # -- baskets ----------------------------------------------------------
    def bom_for(self, basket_id: str) -> list:
        return [r for r in self.bom if r["ProductId"] == basket_id]

    def usable_stock(self, as_of: date = DEFAULT_AS_OF) -> dict[str, float]:
        """Usable units per part: same strict >21 day rule as
        next_expiring, so every calculation draws from one pool."""
        stock: dict[str, float] = defaultdict(float)
        for lot in self.lots:
            if self.is_usable(lot, as_of):
                stock[lot["ProductId"]] += lot["_qty"]
        return dict(stock)

    def packable(self, basket_id: str, as_of: date = DEFAULT_AS_OF, stock=None) -> dict:
        """How many baskets of one type can be packed FEFO-first.

        Binding part is the part whose stock runs out first. Also reports
        how many of the units used would come from lots expiring before
        the at-risk horizon (the waste-avoidance lever).
        """
        if stock is None:
            stock = self.usable_stock(as_of)
        bom = self.bom_for(basket_id)
        if not bom:
            return {"basket": basket_id, "packable": 0, "binding_part": None,
                    "detail": []}
        limit = None
        binding = None
        detail = []
        for row in bom:
            need = float(row["Quantity"])
            have = stock.get(row["ItemId"], 0.0)
            can = int(have // need) if need else 0
            detail.append({"part": row["ItemId"], "per_basket": need,
                           "stock": int(have), "can_pack": can})
            if limit is None or can < limit:
                limit, binding = can, row["ItemId"]
        # Units drawn from at-risk lots if we pack `limit` baskets FEFO.
        at_risk_units = 0
        for row in bom:
            need = float(row["Quantity"]) * (limit or 0)
            remaining = need
            for lot in self.lots_for_part(row["ItemId"]):
                if remaining <= 0:
                    break
                if not self.is_usable(lot, as_of):
                    continue
                take = min(lot["_qty"], remaining)
                if lot["_exp"] < AT_RISK_HORIZON:
                    at_risk_units += take
                remaining -= take
        return {"basket": basket_id, "packable": limit or 0,
                "binding_part": binding,
                "at_risk_units_used": int(at_risk_units), "detail": detail}

    def basket_plan(self, as_of: date = DEFAULT_AS_OF) -> dict:
        """All 8 baskets: packable quantity vs the demand plan."""
        demand: dict[str, float] = defaultdict(float)
        for row in self.demand:
            demand[row["Product"]] += float(row["Quantity"])
        baskets = sorted({r["ProductId"] for r in self.bom},
                         key=lambda b: -demand.get(b, 0))
        # Sequential allocation against one shared pool, largest demand
        # first, stock consumed as baskets are allocated. "packable" is
        # the independent maximum from the full pool; "allocated" is what
        # the shared pool actually gives this basket in sequence.
        remaining = self.usable_stock(as_of)
        plan = []
        for basket in baskets:
            p = self.packable(basket, as_of)
            alloc = self.packable(basket, as_of, stock=dict(remaining))
            take = min(alloc["packable"], int(demand.get(basket, 0)))
            for row in self.bom_for(basket):
                remaining[row["ItemId"]] = remaining.get(row["ItemId"], 0.0) \
                    - float(row["Quantity"]) * take
            p["allocated"] = take
            p["demand"] = int(demand.get(basket, 0))
            p["name"] = self.products.get(basket, {}).get("Name", basket)
            plan.append(p)
        plan.sort(key=lambda b: b["basket"])
        return {"as_of": as_of.isoformat(),
                "allocation": "sequential, largest demand first, shared pool",
                "baskets": plan}

    # -- orders ------------------------------------------------------------
    def fulfillable_orders(self, as_of: date = DEFAULT_AS_OF,
                           detail_limit: int = 50) -> dict:
        """Open store orders packable right now from FEFO stock.

        Orders are considered in RequestShipDate order; stock is consumed
        as orders are fulfilled, so the result is a real plan, not a
        per-order independent check. Open = Status Open or PartialShip
        (520 orders in the snapshot).
        """
        stock = self.usable_stock(as_of)
        lines_by_order: dict[str, list] = defaultdict(list)
        for line in self.order_lines:
            lines_by_order[line["OrderId"]].append(line)
        open_orders = [o for o in self.orders if o["Status"] in ("Open", "PartialShip")]
        open_orders.sort(key=lambda o: o.get("RequestShipDate", ""))
        fulfillable, detail = [], []
        by_status = {"Open": [], "PartialShip": []}
        for order in open_orders:
            need: dict[str, float] = defaultdict(float)
            for line in lines_by_order.get(order["ID"], []):
                for row in self.bom_for(line["ProductId"]):
                    need[row["ItemId"]] += float(row["Quantity"]) * float(line["Quantity"])
            if all(stock.get(part, 0.0) >= qty for part, qty in need.items()):
                for part, qty in need.items():
                    stock[part] -= qty
                fulfillable.append(order["ID"])
                by_status[order["Status"]].append(order)
                if len(detail) < detail_limit:
                    detail.append({"order": order["ID"],
                                   "customer": order["CustomerId"],
                                   "value": float(order["OrderValue"]),
                                   "ship_by": order.get("RequestShipDate", "")})
        return {"as_of": as_of.isoformat(),
                "open_orders": len(open_orders),
                "fulfillable": len(by_status["Open"]),
                "fulfillable_open": len(by_status["Open"]),
                "fulfillable_partialship": len(by_status["PartialShip"]),
                "partialship_note": ("PartialShip lines carry no shipped "
                    "quantity in the dataset, so PartialShip is reported "
                    "separately and excluded from the headline count"),
                "fulfillable_value": round(
                    sum(float(o["OrderValue"]) for o in by_status["Open"]), 2),
                "fulfillable_partialship_value": round(
                    sum(float(o["OrderValue"])
                        for o in by_status["PartialShip"]), 2),
                "detail": detail}


class WasteCounter:
    """Waste-avoided counter: units drawn from at-risk lots by real packs.

    It only moves when Sam records a pack, never a projection. Persisted
    as JSON next to the app so a restart keeps the count.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.total = 0
        if self.path.exists():
            try:
                self.total = int(json.loads(self.path.read_text()).get("waste_avoided_units", 0))
            except (ValueError, KeyError):
                self.total = 0

    def record(self, units: int) -> int:
        self.total += int(units)
        self.path.write_text(json.dumps({"waste_avoided_units": self.total}))
        return self.total


class ScoData(Data):
    """Same logic, records read live from SCO Data API instead of CSVs.

    SCO_BASE env selects it, for example http://localhost:52774 inside a
    Codespace or beside the SCO container. Records are normalized to the
    CSV shape the logic above already understands, so every number is
    computed the same way from either source.
    """

    def __init__(self, base: str | None = None):
        import base64
        import urllib.request

        self.base = (base or os.environ.get("SCO_BASE", "")).rstrip("/")
        self._auth = base64.b64encode(
            os.environ.get("SCO_AUTH", "superuser:SYS").encode()).decode()
        self._urllib = urllib.request

        def fetch(obj):
            out, page = [], 0
            while True:
                req = self._urllib.Request(
                    f"{self.base}/api/SC/scdata/v1/{obj}?pageSize=1000&pageIndex={page}")
                req.add_header("Authorization", "Basic " + self._auth)
                with self._urllib.urlopen(req, timeout=60) as r:
                    batch = json.loads(r.read().decode())
                out.extend(batch)
                if len(batch) < 1000:
                    return out
                page += 1

        self.lots = [{
            "id": r["uid"], "ProductId": r.get("productId", ""),
            "LocationId": r.get("siteLocationId", ""),
            "Quantity": r.get("quantity", 0),
            "ExpirationDate": (r.get("expirationDate") or "")[:10],
        } for r in fetch("productinventories")]
        self.products = {r["uid"]: {"ID": r["uid"], "Name": r.get("name", r["uid"])}
                         for r in fetch("products")}
        self.bom = [{
            "ProductId": r.get("productId", ""),
            "ItemId": r.get("itemId") or r.get("componentProductId", ""),
            "Quantity": r.get("quantity", 0),
        } for r in fetch("billofmaterials")]
        self.demand = [{
            "Product": r.get("productId", ""), "Quantity": r.get("quantity", 0),
        } for r in fetch("demandplans")]
        self.orders = [{
            "ID": r["uid"], "CustomerId": r.get("customerId", ""),
            "Status": r.get("orderStatus", ""),
            "OrderValue": r.get("orderValue", 0),
            "RequestShipDate": (r.get("requestedShipDate") or r.get("requestShipDate") or "")[:10],
        } for r in fetch("salesorders")]
        self.order_lines = [{
            "OrderId": r.get("orderId", ""), "ProductId": r.get("productId", ""),
            "Quantity": r.get("quantity", 0),
        } for r in fetch("salesorderlines")]
        self.suppliers = {r["uid"]: r.get("name", r["uid"])
                          for r in fetch("suppliers")}
        self.supply_shipments = fetch("supplyshipments")
        for lot in self.lots:
            lot["_qty"] = float(lot["Quantity"])
            lot["_exp"] = date.fromisoformat(lot["ExpirationDate"])

    def supplier_kpi(self) -> dict:
        """Late rate per supplier, both references stated.

        Requested reference: actual arrival after requestedTimeOfArrival.
        Committed reference: actual arrival after committedTimeOfArrival.
        Population: delivered supply shipments only.
        """
        per: dict[str, dict] = {}
        for s in self.supply_shipments:
            actual = s.get("actualTimeOfArrival")
            if not actual:
                continue
            e = per.setdefault(s.get("supplierId", ""), {
                "supplier": s.get("supplierId", ""),
                "name": self.suppliers.get(s.get("supplierId", ""), ""),
                "delivered": 0, "late_vs_requested": 0,
                "late_vs_committed": 0})
            e["delivered"] += 1
            if s.get("requestedTimeOfArrival") and actual > s["requestedTimeOfArrival"]:
                e["late_vs_requested"] += 1
            if s.get("committedTimeOfArrival") and actual > s["committedTimeOfArrival"]:
                e["late_vs_committed"] += 1
        out = []
        for e in per.values():
            n = e["delivered"] or 1
            e["late_pct_requested"] = round(100 * e["late_vs_requested"] / n, 1)
            e["late_pct_committed"] = round(100 * e["late_vs_committed"] / n, 1)
            out.append(e)
        total = sum(e["delivered"] for e in out)
        return {"population": "delivered supply shipments",
                "delivered": total,
                "late_vs_requested": sum(e["late_vs_requested"] for e in out),
                "late_vs_committed": sum(e["late_vs_committed"] for e in out),
                "suppliers": sorted(out, key=lambda e: -e["late_pct_committed"])}


def load_data():
    """SCO when SCO_BASE is set, CrunchCo CSVs otherwise."""
    if os.environ.get("SCO_BASE"):
        return ScoData()
    return Data()


Data.supplier_kpi = ScoData.supplier_kpi
