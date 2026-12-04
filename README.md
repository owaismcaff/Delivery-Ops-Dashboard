# Delivery Ops Dashboard (FASR)

A Flask web app: upload each day's raw CSV export and it merges into a
running history. Shows KPI cards with period-over-period deltas, a
FASR/RTO/NDR trend chart with order volume underneath, cut tables (Overall,
1D Cut, 2D Cut) by Brand/Channel/Payment mode/State/Status/Courier, and a
separate Attempt Analysis tab.

**For the full operational handover** (environment variables, admin access,
how data gets in, known data-quality gotchas, deployment) **see
[`HANDOVER.md`](HANDOVER.md).** This file is just a quick start.

## Setup (one-time)

```bash
pip install -r requirements.txt
```

## Run

```bash
python webapp.py
```

Opens at **http://127.0.0.1:5000**. Leave the terminal window open while
using the dashboard; close it (Ctrl+C) to stop the server.

## Submitting a change

Follow the house process doc ("How We Update Dashboards from Now On") —
pull `dev` before starting, hand changes back via a PR into `dev` or a zip,
never commit secrets.
