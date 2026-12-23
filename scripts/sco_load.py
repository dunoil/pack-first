"""Load CrunchCo CSV rows into SCO via direct Data API record creation.

Bulkupload contract is undocumented in the served OpenAPI spec, so this
loader POSTs one JSON record per row. Field names are camelCased CSV
headers, ID/id/bomid become uid. Usage:
  SCO_BASE=http://localhost:52774 python3 scripts/sco_load.py [dataset_dir]
"""
import base64
import csv
import json
import os
import re
import sys
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = os.environ.get("SCO_BASE", "http://localhost:52774")
AUTH = base64.b64encode(b"superuser:SYS").decode()
DATASET = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sc-contest/dataset")

# csv file -> SCO object path, in dependency order
PLAN = [
    ("locations.csv", "locations"),
    ("suppliers.csv", "suppliers"),
    ("customers.csv", "customers"),
    ("carriers.csv", "carriers"),
    ("products.csv", "products"),
    ("productInventory.csv", "productinventories"),
    ("BOM.csv", "billofmaterials"),
    ("demandPlan.csv", "demandplans"),
    ("salesOrders.csv", "salesorders"),
    ("salesOrderLines.csv", "salesorderlines"),
    ("purchaseOrders.csv", "purchaseorders"),
    ("supplyShipments.csv", "supplyshipments"),
]


def field(name):
    if name in ("ID", "id", "bomid"):
        return "uid"
    name = re.sub(r"[^A-Za-z0-9]+(.)", lambda m: m.group(1).upper(), name)
    name = name.replace(" ", "")
    return name[0].lower() + name[1:]


RENAMES = {
    "locationId": "siteLocationId", "location": "siteLocationId",
    "product": "productId",
    "parentItemId": "parentProductId",
    "requestShipDate": "requestedShipDate",
    "unitOfMeasure": "uom", "quantityUOM": "uom", "shipTo": "shipToLocationId",
    "shipDate": "actualShipDate", "eta": "estimatedTimeOfArrival",
    "deliveryDate": "actualTimeOfArrival",
    "requestedDeliveryDate": "requestedTimeOfArrival",
    "committedDeliveryDate": "committedTimeOfArrival",
    "originId": "originLocationId", "destinationId": "destinationLocationId",
    "carrierID": "carrierId",
}


def value(v):
    if v == "" or v is None:
        return None
    if v in ("YES", "NO"):
        return v == "YES"
    m = re.match(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})$", v)
    if m:
        return f"{m.group(1)}T{m.group(2)}Z"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", v):
        return v + "T00:00:00Z"
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def post(path, record):
    req = urllib.request.Request(BASE + "/api/SC/scdata/v1/" + path, method="POST")
    req.add_header("Authorization", "Basic " + AUTH)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data=json.dumps(record).encode(), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")[:200]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:200]
        if "already exists" in body or "Duplicate uid" in body and record.get("uid"):
            req = urllib.request.Request(
                BASE + "/api/SC/scdata/v1/" + path + "/" + str(record["uid"]),
                method="PUT")
            req.add_header("Authorization", "Basic " + AUTH)
            req.add_header("Content-Type", "application/json")
            payload = dict(record)
            payload.setdefault("lineItems", [])
            try:
                with urllib.request.urlopen(
                        req, data=json.dumps(payload).encode(), timeout=30) as r:
                    return r.status, r.read().decode("utf-8", "replace")[:200]
            except urllib.error.HTTPError as e2:
                return e2.code, e2.read().decode("utf-8", "replace")[:200]
        return e.code, body
    except Exception as e:
        return 0, f"{type(e).__name__}: {e}"


OBJECT_NAMES = {
    "locations": "Location", "suppliers": "Supplier", "customers": "Customer",
    "carriers": "Carrier", "products": "Product",
    "productinventories": "ProductInventory", "billofmaterials": "BOM",
    "demandplans": "DemandPlan", "salesorders": "SalesOrder",
    "salesorderlines": "SalesOrderLine", "purchaseorders": "PurchaseOrder",
    "supplyshipments": "SupplyShipment",
}


def allowed_fields(path):
    name = OBJECT_NAMES.get(path)
    if not name:
        return None
    req = urllib.request.Request(BASE + "/api/SC/scmodel/v1/objects/" + name)
    req.add_header("Authorization", "Basic " + AUTH)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            definition = json.loads(r.read().decode())
        return {a["name"] for a in definition.get("attributes", [])} | {"uid"}
    except Exception:
        return None


def load(csv_name, path):
    rows = list(csv.DictReader(open(DATASET / csv_name)))
    allowed = allowed_fields(path)
    records = []
    for row in rows:
        rec = {}
        for k, v in row.items():
            fv = value(v)
            fk = RENAMES.get(field(k), field(k))
            if fk == "status" and path in ("salesorders", "purchaseorders"):
                fk = "orderStatus"
            if fk == "lineNumber":
                fv = str(fv)
            if fv is not None and (allowed is None or fk in allowed):
                rec[fk] = fv
        records.append(rec)
    ok = fail = 0
    sample = ""
    with ThreadPoolExecutor(max_workers=8) as ex:
        for status, body in ex.map(lambda r: post(path, r), records):
            if status in (200, 201):
                ok += 1
            else:
                fail += 1
                if not sample:
                    sample = f"{status} {body}"
    print(json.dumps({"file": csv_name, "path": path, "rows": len(rows),
                      "ok": ok, "fail": fail, "sample_error": sample}), flush=True)


if __name__ == "__main__":
    for csv_name, path in PLAN:
        load(csv_name, path)
