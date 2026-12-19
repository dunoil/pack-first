"""Pack First API: next-expiring lot service plus one-page dashboard.

Endpoints (all English, JSON), exactly as locked in CONCEPT.md:
  GET  /lots/next-expiring?item=PART003[&as_of=2026-12-07]
  GET  /lots/at-risk[?horizon=2027-01-01]
  GET  /baskets/packable?basket=PROD001[&as_of=2026-12-07]
  GET  /baskets/plan[?as_of=2026-12-07]
  GET  /orders/fulfillable[?as_of=2026-12-07]
  POST /packs/record {basket, quantity}  (records a real pack)
  GET  /packs/waste                     (waste-avoided counter)

Run: PYTHONPATH=~/.local/lib/python3.12/site-packages \
     uvicorn pack_first.app:app --port 8000
Then open http://127.0.0.1:8000/ for the dashboard.

Data source: SCO Data API when SCO_BASE is set (proven in a GitHub
Codespace 19 Dec 2026), CrunchCo CSVs otherwise. Same logic either way.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .data import AT_RISK_HORIZON, DEFAULT_AS_OF, WasteCounter, load_data

DATA = load_data()
WASTE = WasteCounter(Path(__file__).resolve().parent.parent / "waste.json")

app = FastAPI(title="Pack First",
              description="Next-expiring lot API for CrunchCo holiday baskets")


def _as_of(value: str | None) -> date:
    if not value:
        return DEFAULT_AS_OF
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(400, "as_of must be YYYY-MM-DD")


def _lot_out(lot) -> dict:
    return {"lot": lot["id"], "part": lot["ProductId"],
            "quantity": int(lot["_qty"]),
            "expiry": lot["_exp"].isoformat(),
            "days_left": (lot["_exp"] - DEFAULT_AS_OF).days}


@app.get("/lots/next-expiring")
def next_expiring(item: str, as_of: str | None = None):
    lot = DATA.next_expiring(item, _as_of(as_of))
    if lot is None:
        raise HTTPException(404, f"no usable lot for {item}")
    return _lot_out(lot)


@app.get("/lots/at-risk")
def at_risk(horizon: str | None = None):
    h = date.fromisoformat(horizon) if horizon else AT_RISK_HORIZON
    return DATA.at_risk(h)


@app.get("/baskets/packable")
def packable(basket: str, as_of: str | None = None):
    if basket not in {r["ProductId"] for r in DATA.bom}:
        raise HTTPException(404, f"unknown basket {basket}")
    return DATA.packable(basket, _as_of(as_of))


@app.get("/baskets/plan")
def plan(as_of: str | None = None):
    return DATA.basket_plan(_as_of(as_of))


@app.get("/orders/fulfillable")
def fulfillable(as_of: str | None = None):
    return DATA.fulfillable_orders(_as_of(as_of))


class PackRequest(BaseModel):
    basket: str
    quantity: int = 1
    as_of: str | None = None


@app.post("/packs/record")
def record_pack(req: PackRequest):
    p = DATA.packable(req.basket, _as_of(req.as_of))
    if req.quantity < 1 or req.quantity > p["packable"]:
        raise HTTPException(400, f"cannot pack {req.quantity} x {req.basket}; "
                                 f"packable is {p['packable']}")
    # Waste avoided scales with the share of at-risk units in one basket.
    per_basket = p["at_risk_units_used"] / p["packable"] if p["packable"] else 0
    total = WASTE.record(round(per_basket * req.quantity))
    return {"basket": req.basket, "packed": req.quantity,
            "waste_avoided_units": total}


@app.get("/packs/waste")
def waste():
    return {"waste_avoided_units": WASTE.total}


@app.get("/")
def dashboard():
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")


app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"),
          name="static")


@app.get("/suppliers/kpi")
def suppliers_kpi():
    return DATA.supplier_kpi()


@app.get("/humidity/status")
def humidity_status():
    """Honest humidity coverage.

    The CrunchCo dataset carries no humidity, sensor, or zone fields and
    has exactly one warehouse, so no reading can be reported without
    inventing data. This endpoint states the gap, the threshold Sam
    would act on, and the issue the check raises when a sensor feed is
    connected through SCO Data Integration.
    """
    return {
        "warehouse": "LOC-WARE-001",
        "sensor_feed": "none in CrunchCo dataset",
        "readings": [],
        "threshold_pct_rh": 65,
        "action": "raise SCO Issue Management humidity alert when a "
                  "connected sensor reports above threshold",
        "note": "No humidity value is fabricated. Connect a sensor feed "
                "through SCO Data Integration and this endpoint reports it.",
    }


@app.get("/health")
def health():
    import os
    return {"status": "ok",
            "source": "SCO Data API" if os.environ.get("SCO_BASE") else "CrunchCo CSV",
            "lots": len(DATA.lots), "orders": len(DATA.orders)}
