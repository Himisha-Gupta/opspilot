# OpsPilot
### Inventory planning during supplier outages

A retail planner needs to decide where to send scarce stock. OpsPilot estimates uncovered demand across five simulated US warehouses, recommends transfers and records approved changes in SQLite. The dashboard shows how much exposure remains even after the best feasible moves.

## Run locally

Use Python 3.12 and Bash. On a Mac, from the project folder run

    bash launch.sh

Press Return at the hidden key prompt for local calculations. Open http://127.0.0.1:8040 and keep Terminal open. Stop with Control+C. The separate approval key printed by the launcher changes each session. Use it only to apply transfers in the demo. Keep both keys private.

The launcher uses an existing ~/Downloads/OpsPilot/.venv if present, otherwise it installs requirements in .venv. For a standalone checkout without automatic migration use

    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m uvicorn app:app --port 8040

This standalone command defaults to a read-only synthetic demo in ops.db. The launcher uses planner.db. On first use the launcher looks for an existing planner.db in ~/Downloads/OpsPilot-Final, then ~/Downloads/OpsPilotV3 then OpsPilotV2, then november.db in OpsPilot. It copies via SQLite backup. Future sessions use the new copy. Browser pins are temporary. Move planner.db outside the repo while stopped to start a new migration.

## Demonstrate a decision

1. Set Atlas, ten days and zero extra demand. Inspect city transfers and the shortage heatmap.
2. Click Compare Atlas & Orion. The backend recalculates both plans using one inventory snapshot. Ask which warehouse has the highest remaining exposure.
3. Save a forecast, change the outage duration and save again. Ask “Compare saved scenarios”. Compare before approving because approval changes stock and clears pinned results.
4. Approve once locally and inspect the audit history. A stale plan from a second tab must be recalculated.

## Data and findings

The included CSV has 15 product-site rows. To calibrate a new planner database, extract the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) into ~/Downloads/olist before first launch. Orders, products and order items are required. The history view counts line items by purchase month for delivered orders. The November 2017 volume of 8,475 was 2.0522 times the monthly mean for 2017. This single factor scales synthetic daily rates. Products, warehouses, freight and dollar values are simulated. The historical chart can refresh independently of the inventory snapshot.

| Supplier outage, 10 days | Initial exposure | After transfers | Freight | Net benefit |
|---|---:|---:|---:|---:|
| Atlas | $195,035 | $135,541 | $3,480 | $56,014 |
| Orion | $181,634 | $180,989 | $25 | $620 |

These reference runs use the November multiplier and untouched starting stock. Orion leaves $45,448 more exposed. The planner should investigate backup supply there. The model estimates impact conditional on an outage and does not estimate outage probability.

## Architecture and safeguards

- FastAPI serves the dashboard and /docs. The client posts scenarios to /simulate and /ask. The question parser recognizes Atlas, Orion, whole days and a percent increase. Use saved scenarios for different durations.
- SciPy HiGHS chooses integer shipments per product to maximize recovered sales less shipping costs. Donors preserve local reserves and receivers cannot exceed shortages. Unaffected sites keep two days of stock. Transfers arrive instantly. Sales recovered less freight is a proxy for benefit, not profit.
- /approve verifies the manager key and recalculates the plan inside a SQLite write transaction. A digest detects changes to the scenario, inventory or audit version. The shared demo credential provides no individual identity.
- Local summaries rank residual exposure. Optional Gemini explanations use the question, simulated rows, moves, comparison summaries and monthly aggregates. Never enter sensitive data. API terms and quota depend on your project. The model cannot commit transfers.
- A single process allows one in-flight model request. HTTP 429 and 503 trigger a pause of at least 60 seconds and honor longer numeric Retry-After values. Successful explanations are cached in memory for 15 minutes, up to 64 entries, keyed on question, model, inventory version, comparison and monthly totals. Restarts clear this process state. Respect earlier limits even after restarting.

## Verification

In the activated Python environment run

    python -m unittest -v
    python evaluate.py

The tests cover database migration, approval replay, inventory conservation, the November comparison and mocked model responses. The seeded benchmark compares 100 synthetic scenarios against fixed CSV-order allocation. The optimizer won 96, tied four and improved estimated net benefit by $557.28 on average. Inspect results.csv for every case. This measures performance against one heuristic, not observed savings.

## Deployment

    docker build -t opspilot .
    docker run --rm -p 127.0.0.1:8000:8000 opspilot

For a public demo use a Docker web service with this repository root, /health as the health check, one instance and no API or approval credentials. Expect 15 inventory rows. The container uses synthetic data and local summaries. The Olist history requires local files. Do not enable public Gemini or writes without adding authentication, rate limits, persistent storage and per-user authorization. CI runs tests, evaluation, container build and a health check.

## Historical seller replay at /history

Run bash launch.sh with olist_orders_dataset.csv, olist_order_items_dataset.csv, olist_products_dataset.csv, olist_sellers_dataset.csv and olist_geolocation_dataset.csv in ~/Downloads/olist. The local importer streams coordinates, filters for seller postal prefixes and writes historical.json. The generated file is ignored by Git and Docker. Do not publish raw records or seller data. The Docker demo only includes the synthetic planner.

For April through July 2018, select the top 25 sellers by line items in the previous three calendar months. Forecast each seller-product count using the previous month and the three-month mean. Compare both with actual items using pooled mean absolute error over the union of historical and target products per seller. This retrospective analysis conditions on eventual delivered status. It excludes cancellations and unobserved demand and cannot establish real-time forecasting performance. The target month never determines seller rank or backup candidates.

The outage scenario assumes all the selected seller's delivered items in that month were exposed. A product with another prior seller has a potential backup. No capacity or replacement price is assumed. Recorded item values exclude freight. Late orders count distinct seller-order pairs with known dates that arrived after the estimated calendar day. Multi-seller delays cannot be attributed to any individual seller. Coordinates are averages for a five-digit postal prefix within Brazil's approximate bounding box.

The historical evaluation and US optimizer benchmark are separate. The backtest measures item count errors. It does not validate hypothetical transfer savings.
