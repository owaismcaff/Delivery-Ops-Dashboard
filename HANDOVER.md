# Delivery Ops Dashboard (FASR) — Handover Doc

This is the live operational handover for whoever maintains this dashboard
going forward. It's accurate as of 2026-12-04. (The repo's `README.md` is
outdated — it describes an older Streamlit version of this app from before
the September 2026 rewrite to Flask; don't follow it.)

For how to actually submit a code change (branching, PRs, zip handoff),
follow the separate house process doc ("How We Update Dashboards from Now
On"). This doc covers what the dashboard *is* and how it's *run*, not the
change-submission process.

## What this is

A Flask web app (not Streamlit) that tracks FASR (First Attempt Success
Rate), RTO%, and NDR% across mCaffeine/Hyphen/DND orders, built from daily
CSV exports merged into one running history. KPI cards, a trend chart, and
cut tables (Overall / 1D Cut / 2D Cut) by Brand, Channel, Payment mode,
State, Status, and Courier, plus a separate Attempt Analysis tab.

Code: `webapp.py` (routes/HTTP layer), `pipeline.py` (all data
cleaning/metrics logic), `render.py` (table HTML), `charts.py` (Plotly
trend/volume charts), `templates/` + `static/` (UI).

## Running it

**Local/dev:**
```
pip install -r requirements.txt
python webapp.py
```
Opens at `http://127.0.0.1:5000`.

**Production** (how Procfile/render.yaml run it — same command on any host,
including AWS):
```
gunicorn webapp:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 300
```
Stays at **1 worker** deliberately — the data store is a local parquet
file on disk (see below), not a shared database, so more than one worker
process (or more than one running instance) would each hold their own
copy and go out of sync. Don't scale this horizontally as-is.

## Environment variables (set these on whatever host runs this)

| Variable | Required? | What it does |
|---|---|---|
| `FASR_ADMIN_PASSWORD` | Yes, for admin access | The one shared admin password (see below). No default — admin login is simply disabled if unset. |
| `FASR_SECRET_KEY` | Yes, in any real deployment | Fixes the session-signing key. **Without this, every server restart silently logs the admin out** (a new random key is generated each process start otherwise). Generate once with `python -c "import secrets; print(secrets.token_hex(32))"` and keep it fixed. The app prints a warning on startup if this isn't set. |
| `FASR_SECURE_COOKIES` | Set to `1` once behind real HTTPS | Marks the login cookie HTTPS-only. Leave unset for local HTTP testing (setting it would silently break login over plain HTTP). |
| `FASR_DATA_DIR` | Recommended on any host with a persistent disk | Where `raw_store.parquet`, `upload_log.csv`, and cube caches live. Defaults to a local `data/` folder next to the code — fine locally, but on a host that redeploys by replacing the code folder (not just restarting it), point this at a separate persistent volume or your data gets wiped on every deploy. |

Don't commit any of these values anywhere (not in code, not in a zip, not
in a GitHub push) — see the house process doc's "never send secrets" rule.

## Admin access

One shared, fixed admin password (confirmed as the permanent design — no
self-service password reset/change flow exists, and none is planned). It
gates exactly four actions: **Upload**, **Create backup**, **Restore from
backup**, **Reset all stored data**. Viewing the dashboard itself needs no
login — anyone with the link can see all the data; the password only
protects the actions that modify or destroy it.

Login at `/admin/login`. Session-based (a cookie), so it persists until
logout or the server restarts (see `FASR_SECRET_KEY` above for why that
matters).

## How data gets in

Two separate things feed this dashboard — don't confuse them:

1. **The daily automation** (`.claude/Omnivio_GMV_Automate/` — a *separate*
   project, not part of this repo) exports the day's data from Omnivio
   ControlTower and uploads it here automatically. See that project's own
   `SKILL.md` for how it works.
2. **Manual upload** — the sidebar's "Upload daily data" form (admin-only),
   accepts one or more CSVs at once, 5GB/file.

Either way, uploads go through `pipeline.clean_upload()`, which:
- **Auto-detects the file format** — the original "GMV Table" format, or
  the newer "Final Base Table" format (90+ columns, one row per order;
  detected by the presence of a `display_order_code` column). Both get
  normalized to the same internal column names before anything else runs.
- **Deduplicates by Order code**, keeping the row with the latest `Order
  date` when an order appears more than once in a file (e.g. it bounced
  between couriers on a reattempt) — sorted explicitly before deduping,
  not relying on file order (confirmed file order is newest-first only
  ~92% of the time, not reliable on its own).
- Merges into `raw_store.parquet`: new Order codes are added, existing
  ones are updated in place (not duplicated).

## Known data-quality gotchas (check these before trusting a new number)

These are real issues found and confirmed in this dashboard's actual data —
worth knowing so a future "why does this number look wrong" question
doesn't start from scratch:

- **A new channel defaults to Brand = "Unknown"**, not an error. Brand is
  looked up from `channel_name` via a hardcoded table
  (`pipeline.py` → `_CHANNEL_BRAND_GROUPS`), not inferred from naming
  patterns — channel names aren't reliable for this (e.g. `HYPD` is
  actually Mcaffeine, not Hyphen; `FIEN_SHOPIFY` is also Mcaffeine). When
  a brand launches a new channel, add it to that dict manually, or it'll
  sit under "Unknown" indefinitely.
- **DND's `first_ofd_date` field is essentially always empty** (~99.9%
  null, including on `Delivered` orders) — confirmed via the raw data
  store, not a dashboard bug. Since every view in this dashboard (KPI
  cards, every cut, every tab) filters/buckets on `first_ofd_date`, DND
  orders are effectively invisible everywhere despite real volume
  existing in the data (by Order date). This points to DND's source
  export not carrying a populated first-attempt-date field — needs
  investigating on the data-source side, not fixable in this app.
- **A courier's tracking feed can silently die** — confirmed for DTDC:
  from 2026-09-11 onward, every DTDC row shows exactly 1 attempt and
  `Final Status2 = Delivered` (100% FASR), with zero RTOs/NDRs, vs. a
  normal realistic spread before that date. No real courier performs
  that well — this was a dead `Attempt counts`/`Final Status2` feed for
  that courier, not genuine performance. **If any courier or channel
  suddenly shows suspiciously perfect numbers, check whether its
  `Attempt counts` column still has real variation** before reporting
  the number as real.

## Methodology note: this dashboard is FOD-date, not Order-date

Every metric here is bucketed by `first_ofd_date` (when an order first
went out for delivery), not `Order date` (when it was placed). This is
necessary to get a "yesterday" or daily number at all (an Order-date
cohort isn't complete until every order in it has resolved), but it means:
- A given date's numbers can include orders placed days/weeks earlier.
- Orders cancelled/RTO'd *before* ever reaching a courier (0th attempt)
  are invisible to every metric here, since they never get a
  `first_ofd_date` — not a bug, just an inherent blind spot of this
  framing. If a true Order-date/cohort view is ever needed (e.g. for
  monthly reporting reconciled against other BI tools), that would need
  to be built as a genuinely separate view, not a toggle on this one —
  see commit history/memory for why a prior attempt at a shared
  toggle-based dual-date view was reverted.

## Backup / Reset / Restore

- **Create backup** — single slot, overwritten every time; not automatic,
  not versioned. Only exists if someone deliberately clicked it.
- **Restore from backup** — copies that single slot back over the live
  store. No-op if no backup was ever made.
- **Reset all stored data** — wipes the store and upload log entirely.
  Make a backup first if there's any chance you'd want the data back.

## GitHub

Repo: `github.com/owaismcaff/Delivery-Ops-Dashboard`. **Only a `main`
branch exists today — no `dev` branch yet.** The house process doc assumes
every dashboard has a `dev` branch as its source of truth; that needs to
be created before this repo can follow that PR-based workflow as written.

## Questions

Soumya (soumya.shah@mcaffeine.com) or Arraddhya (arraddhya.khare@mcaffeine.com)
per the house process doc, for anything about the submission process itself.
For anything about how this dashboard's data/logic actually works, start
from this doc and `pipeline.py`'s inline comments — most of the non-obvious
reasoning (why a column is derived a certain way, why a dedup rule exists,
etc.) is documented right next to the code it explains.
