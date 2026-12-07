# Pack First

Next-expiring lot API plus one-page dashboard for CrunchCo Distribution
(holiday gift baskets). InterSystems Holiday Rush Supply Chain contest,
entry 1. Build started 7 Dec 2026; code deadline 21 Dec 2026 12:59 WITA.

## What it answers

Sam, the warehouse manager, has to pack 10,970 holiday baskets and clear
520 open store orders, while 59 of 120 lots (66,280 units, 54% of stock)
expire before 1 Jan 2027. Pack First answers: which lot do I pack first?

## Run it (VM, plain Python, no Docker needed)

```
cd pack-first
PYTHONPATH=~/.local/lib/python3.12/site-packages:$PYTHONPATH python3 scripts/verify.py
PYTHONPATH=~/.local/lib/python3.12/site-packages:$PYTHONPATH uvicorn pack_first.app:app --port 8000
```

Then open http://127.0.0.1:8000/ for the dashboard. FastAPI 0.165 and
uvicorn are installed in ~/.local/lib/python3.12/site-packages (pip --user);
the VM's default sys.path does not include that directory, hence PYTHONPATH.

## Endpoints

- `GET /lots/next-expiring?item=PART003` — earliest-expiring usable lot.
  Skips expired lots and lots expiring within 3 weeks, per contest Task 2.
- `GET /lots/at-risk?horizon=2027-01-01` — lots expiring before the horizon,
  grouped per part. Default horizon 2027-01-01.
- `GET /baskets/packable?basket=PROD001` — how many can be packed FEFO-first,
  which part binds, and how many at-risk units packing would consume.
- `GET /baskets/plan` — all 8 baskets, packable vs demand plan.
- `GET /orders/fulfillable` — open orders packable right now from FEFO stock.
- `POST /packs/record` — record a real pack; moves the waste-avoided counter.
- `GET /packs/waste` — waste-avoided counter (only moves on real packs).

## Verified numbers (7 Dec 2026, against the local CrunchCo CSVs)

"Horizon" means strictly before the date, which reproduces the 28 Nov
verified counts exactly:

- 120 lots, 122,783 units; 8 lots expired before the 11 Dec snapshot
- 59 lots / 66,280 units expire before 2027-01-01; 111 lots before 2027-01-31
- Demand 10,970 baskets; total packable 8,376, shortfall 2,594
- 6 of 8 baskets fall short of demand. Bottlenecks are scarcity, not expiry:
  PART001 has only 70 usable units (binds PROD002 at 35, PROD004 at 70,
  PROD007 at 35); PART004 has 393 (binds PROD001 at 393, PROD008 at 131).
- 240 of 520 open orders are fulfillable right now, worth $19,331.02 of
  $52,189.67. The rest wait on PART001 / PART004 stock.

## What is still missing

1. **SCO as system of record.** Data today comes from the local CSVs in
   `../research/downloads/sc-developer-contest-setup/dataset/`. When SCO CE
   runs on Duan's PC, `pack_first/data.py` (the `Data` class) is replaced by
   calls to the SCO Data API `/api/SC/scdata/v1/`; the routes above do not
   change. SCO cannot run on this VM (containers cannot start, seccomp
   blocks setns, proven 28 Nov 2026).
2. **GitHub repo.** Public, MIT: https://github.com/dunoil/pack-first,
   created and pushed 7 Dec 2026. No submission without Duan's final approval.
3. **Technology Bonus details.** Checked live 7 Dec 2026 07:20 WITA on
   https://openexchange.intersystems.com/contest/50: registration starts
   7 Dec 2026 12:00 AM EST (13:00 WITA), 0 applications registered, and the
   bonus list is still names only (Docker, IPM, Online Demo, Embedded
   Python, BI Visualization, articles, video, survey, dataset, SCO bug
   finds, Community Idea), with no point values or detailed requirements.
   Do not wait for the bonus table to build; the bonuses Pack First can
   plausibly claim later are Docker (PC), Online Demo, Embedded Python,
   Video, and a First Article.
4. **Demo video** (max 2 min for the judge test in CONCEPT.md) and the
   Open Exchange listing, both due before 21 Dec 12:59 WITA.
