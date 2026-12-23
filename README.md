# Pack First

TL;DR: Pack First answers Sam's Monday morning question for CrunchCo
Distribution: which lot do I pack first before it expires, which
baskets can we actually pack, which open orders can ship, and which
suppliers keep arriving late. It reads InterSystems Supply Chain
Orchestrator through its Data API, applies a strict more-than-21-days
shelf life rule, and shows every number with its population and
definition so a judge can verify it in minutes.

## The problem

CrunchCo must pack 10,970 holiday baskets while 520 store orders sit
open or partially shipped. Of 120 inventory lots holding 122,783
units, 59 lots with 66,280 units expire before 1 Jan 2027. Packing in
the wrong order wastes stock that was still good, and promising
baskets the parts cannot support wastes the customer's trust.

## What it does, mapped to the contest tasks

1. Supplier Performance KPI: `GET /suppliers/kpi` reports lateness per
   supplier against both references, requested date and committed
   date, because they answer different questions. Population is
   delivered supply shipments: 1,667 delivered, 286 late vs requested
   (17.2 percent), 673 late vs committed (40.4 percent).
2. Next-Expiring Lot API: `GET /lots/next-expiring?item=PART003`
   returns the earliest-expiring usable lot. Strict rule: a lot with
   21 days or less of shelf life left on the ship date is skipped.
   Named boundary case: the PART004 lot expiring 1 Jan 2027 is
   exactly 21 days after 11 Dec 2026 and is skipped, the first
   eligible lot is 93 units expiring 4 Jan 2027. This is tested.
3. Humidity Alerts: `GET /humidity/status`. The CrunchCo dataset
   carries no humidity, sensor, or zone fields and has exactly one
   warehouse, so Pack First reports that gap honestly instead of
   inventing readings. It states the 65 percent RH threshold and the
   SCO Issue Management alert a connected sensor feed would raise
   through Data Integration.
4. Warehouse Dashboard: one page at `/` with units at risk, packable
   baskets vs demand, fulfillable open orders, supplier lateness
   both references, humidity status, and a waste-avoided counter
   that only moves when a real pack is recorded.

More endpoints: `GET /lots/at-risk`, `GET /baskets/packable`,
`GET /baskets/plan`, `GET /orders/fulfillable`, `POST /packs/record`,
`GET /packs/waste`, `GET /health`.

## Exact numbers a judge can verify

Snapshot as of 7 Dec 2026 unless stated, strict expiry before horizon:

- 120 lots, 122,783 units, 59 lots and 66,280 units expire before
  1 Jan 2027.
- Next-expiring PART003: lot 111f92ef-a269-4ef6-8e60-475015b0d418,
  2,960 units, expiry 2027-01-11.
- Usable pool at 7 Dec 2026: 61,298 units. One rule everywhere:
  expiry strictly more than 21 days after ship date, enforced by a
  single helper used by next-expiring, basket, and order math.
- PROD001 packable 303, binding part PART004, 606 at-risk units
  used if packed FEFO first from the usable pool.
- Fulfillable now: 117 Open orders, value $8,998.12. PartialShip
  orders are reported separately, 85 fulfillable worth $6,808.58,
  because the dataset carries no shipped quantity per line, so
  charging full PartialShip lines in the headline would overstate.
  Orders considered in requested ship date order, stock consumed
  as orders are fulfilled, from the same 61,298 unit pool.
- Basket plan allocates sequentially against one shared pool,
  largest demand first: 748 baskets allocated in total. The
  packable column is the independent maximum per basket, the
  allocated column is what the shared pool actually gives.
- Supplier lateness: 1,667 delivered, 286 late vs requested, 673
  late vs committed.
- Demand plan total 10,970 baskets. BOM has 39 rows and zero
  substitute rows, so no substitution is ever claimed.

Run `python3 tests.py` for 14 checks covering every number above,
including the PART004 day-21 boundary.

## Run it

CSV mode, no SCO needed:

```bash
pip install -r requirements.txt
python3 tests.py
uvicorn pack_first.app:app --port 8000
```

Open http://127.0.0.1:8000/ for the dashboard.

Docker:

```bash
docker compose up --build
```

## Run it on SCO, proven 19 Dec 2026

Pack First was wired to a live SCO Community Edition 2026.1-1.7.3 in
a GitHub Codespace on 19 Dec 2026. Backend version answered 1.7.3,
the CrunchCo dataset loaded through the Data API, and every count
matched the CSVs: productinventories 120, salesorders 3,620,
salesorderlines 7,161, billofmaterials 39, demandplans 38,
suppliers 6, products 24, locations 17, purchaseorders 1,510,
supplyshipments 1,777. Open plus PartialShip orders equal 520.

Reproduce it:

```bash
bash scripts/codespace_sco_test.sh
SCO_BASE=http://localhost:52774 uvicorn pack_first.app:app --port 8000
```

The test script bakes in the three fixes that run proved: a named
volume with `/external/dur` owned by irisowner 51773, publishing the
SCO private webserver on host port 52774 because webgateway API
routing answered 500, and clearing the change-password flag so REST
auth stops answering 401. Dataset loading uses direct Data API record
creation in `scripts/sco_load.py`, because the bulkupload contract is
undocumented in the served OpenAPI spec. `scripts/sco_verify.py`
asserts counts, order statuses, supplier lateness, and the next
expiring lot from SCO data.

Field traps worth knowing: `siteLocationId` not `locationId`, ISO Z
dates, `isAlternate` boolean, `lineNumber` string, `orderStatus` not
`status`, shipment dates map to `actualTimeOfArrival`,
`requestedTimeOfArrival`, and `committedTimeOfArrival`.

## Technology Bonus Table

| Category | Points | Claim and proof |
| --- | --- | --- |
| Docker Container Usage | 2 | `Dockerfile` and `docker-compose.yml` launch Pack First beside SCO, SCO_BASE selects the SCO data source |
| Video | 3 | Demo video 2:51 showing Sam's Monday question, the checks, and the decision: https://www.youtube.com/watch?v=IZr6HHPpdw4 |
| Complete the Survey | 1 | Contest participant questionnaire completed 20 Dec 2026, confirmation "Your response was submitted", project link included |
| First Article | 2 | Developer Community article published 20 Dec 2026, on moderation: https://community.intersystems.com/post/pack-first-answering-sams-monday-question-supply-chain-orchestrator |

Total claimed: 8 points, all proven above. No other category is claimed. Embedded
Python, IPM, Online Demo, BI Visualization, own dataset, Community
Idea, and Find a Bug are not claimed because Pack First does not
honestly meet them.

## AI disclosure

This entry was built with AI assistance. Every number in this README
is computed from the CrunchCo dataset by the code in this repository
and covered by `tests.py` or `scripts/sco_verify.py`. No result is
claimed that the code cannot reproduce.

## Author

Novia Idawati, Developer Community profile
https://community.intersystems.com/user/novia-idawati
Open Exchange profile
https://openexchange.intersystems.com/user/Novia%20Idawati/N0QAvXTnP9k8cyNvdL8IAgmz7A

MIT licensed.

## Three minute judge guide

1. `pip install -r requirements.txt && python3 tests.py` expect
   14 of 14 checks passed.
2. `python3 scripts/receipt.py` expect sha256
   7738f32e8c8d7e5f2397f1f99466ee06f276493aabb3b25c825b908d96875de4
   in CSV mode. In SCO mode with SCO_BASE set the same numbers and
   hash must come back, because the logic is identical.
3. `uvicorn pack_first.app:app --port 8000` then open
   http://127.0.0.1:8000/ and check 66,280 units at risk, 117 Open
   orders fulfillable plus 85 PartialShip reported separately,
   supplier late 286 requested and 673 committed.
4. Optional SCO proof: `bash scripts/codespace_sco_test.sh` boots
   SCO CE, loads CrunchCo, and asserts every count.

## Definitions, stated once

| Term | Definition used everywhere |
| --- | --- |
| Ship date | The as_of date the caller passes, default 7 Dec 2026 |
| Usable lot | Expiry strictly more than 21 days after ship date |
| At risk | Expiry strictly before the horizon, default 1 Jan 2027 |
| Open orders | Status Open or PartialShip, 520 in the snapshot, reported separately |
| Fulfillable | Open headline, PartialShip separate, ship date order, stock consumed from usable pool |
| Supplier late | Actual arrival after the stated reference date |
| Demand | Demand plan rows only, 10,970 baskets, placed orders separate |

## Criteria to evidence

| Criterion | Evidence in this repo |
| --- | --- |
| Complexity | FEFO allocation, basket feasibility, order fulfilment simulation, dual reference supplier KPI, SCO Data API reader |
| Clarity of Instructions | This README, three minute judge guide, exact expected numbers, receipt hash |
| Developer Experience | One command Docker, CSV mode with no SCO, tests.py, sco_verify.py |
| Applicability | Sam's Monday question answered with named lots, binding parts, and ship or wait counts |
| Usability | One page dashboard, JSON API, honest humidity gap instead of invented readings |

## Limits, honestly

- Humidity has no sensor feed in the dataset, so no reading is
  reported. The endpoint states the gap and the alert contract.
- Pack First runs beside SCO and reads its Data API. It does not run
  Embedded Python inside IRIS and does not claim that bonus.
- Numbers are a snapshot computation, not a live forecast. The
  waste counter only counts packs actually recorded.
