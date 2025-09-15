# MTG Lot Finder (Wallapop + Heuristic Scoring)

Small, testable MVP that finds 2nd-hand **Magic: The Gathering** lots, extracts useful signals, estimates value (V0/V1), and ranks opportunities. Designed to be extended to other marketplaces.

---

## What’s inside

- **config.py** – all knobs (keywords, weights, fees, FX, thresholds…). Can be overridden via `MTG_CONFIG_FILE`.
- **wallapop_cli.py** – reusable Wallapop client + minimal CLI (HTTP + pagination, `time_filter`, etc.).
- **scoring.py** – pure logic (no I/O): text normalization, feature extraction (incl. *card count in title*), knowledge score, V0/V1 valuation, final score.
- **mtg_lot_finder.py** – entrypoint: fetch items (via `wallapop_cli`), map to `Listing`, call `scoring`, print ranking, export CSV.
- **tests/** – unit tests for everything we can cover without network (features, scoring, parsing, CSV writer).

Optional/aux:
- **.github/workflows/mtg-lot-finder.yml** – GitHub Actions workflow to run on a schedule and publish the CSV artifact.

---

## Directory layout

~~~text
.
├── config.py
├── scoring.py
├── wallapop_cli.py
├── mtg_lot_finder.py
├── tests/
│   ├── test_text_utils.py
│   ├── test_features.py
│   ├── test_scoring.py
│   ├── test_parsing_and_csv.py
│   └── ...
~~~

---

## Requirements

- Python **3.10+**
- Install deps with:

```bash
pip install -r requirements.txt
```
---

## Quick start

### 1) Offline (examples only)

~~~bash
python mtg_lot_finder.py
~~~

Produces a console ranking and `score_report.csv`.

### 2) Wallapop (Madrid center, 3 pages, last week, limit 100)

~~~bash
python mtg_lot_finder.py --use-wallapop \
  --keywords "lote cartas magic" \
  --lat 40.4129 --lon -3.6953 \
  --time-filter lastWeek --pages 3 --limit 100
~~~

### 3) Nationwide sweep (multi-center)

~~~bash
python mtg_lot_finder.py --use-wallapop --nationwide --pages 1 --limit 300
~~~

> Tip: `--any-country` disables country filtering (by default we keep `ES` only).

---

## CLI options (summary)

~~~text
--keywords TEXT              Search phrase (default: "lote cartas magic")
--use-wallapop               Call real Wallapop API (else: offline examples)
--lat FLOAT --lon FLOAT      Coordinates for local search
--pages INT                  Pages to paginate per point (default: 2)
--nationwide                 Query several preset city centers across ES
--time-filter {lastWeek,lastMonth}
--limit INT                  Max results to pull (default: 100)
--any-country                Do not filter by country_code (default: ES only)
~~~

---

## Configuration

By default the app imports `config.py` from the project root.  
You can point to an alternative file via the environment variable **`MTG_CONFIG_FILE`**:

~~~bash
export MTG_CONFIG_FILE=/absolute/path/to/my_config.py
python mtg_lot_finder.py --use-wallapop ...
~~~

Internally the loader does something like:

~~~python
cfg_path = os.getenv("MTG_CONFIG_FILE")
if cfg_path:
    cfg = import_config_from_path(cfg_path)  # loads a python module from that path
else:
    import config as cfg
~~~

### What lives in `config.py`

- **Text dictionaries**  
  `TECH_TERMS`, `NOVICE_PHRASES`, `GENERIC_TERMS`

- **Valuation knobs**  
  `BULK_COMMONS_INFREQUENTS_PER_1000_EUR`, `BULK_RARE_EUR`, `GENERIC_RARE_EUR`, `STAPLE_VALUES`

- **Score weights**  
  `WEIGHTS = {"alpha_margen": ..., "beta_ignorance": ..., "gamma_reputacion": ..., "delta_cercania": ...}`

- **Discounts/penalties**  
  `PHOTO_QUALITY_PENALTY`, `STATE_UNCERTAINTY_DISCOUNT`, `REALIZABLE_DISCOUNT`

- **Fees / FX**  
  `MKM_FEE`, `EBAY_FEE`, `DEFAULT_RESALE_FEE`, `CURRENCY_TO_EUR`

- **Alert thresholds**  
  `MIN_ABS_MARGIN_EUR`, `MIN_REL_MARGIN`

> Copy `config.py` into your own file, tweak values, set `MTG_CONFIG_FILE` to point at it.

---

## How scoring works (short version)

1) **Normalize text**: lowercase + simple accent stripping (e.g., “colección” → “coleccion”).

2) **Extract features**:
   - Count **tech terms** (e.g., “fetchland”, “triome”, “rhystic study”).
   - Count **novice phrases** (e.g., “no sé”, “trastero”, “heredadas”).
   - Count **generic terms** (“lote”, “carpeta”, “binder”, “bulk”…).
   - **Photos score** from #images (saturates at 8) → 0..1.
   - **Source casualness**: Wallapop/FB ≈ 1.0, eBay ≈ 0.5, MKM ≈ 0.2.
   - **Card count**: robust regex for “200”, “1.000”, “1 000”, “2k”, etc. Prefer **title** signal when present; otherwise we also read the description.

3) **Knowledge score (0..1)**:  
   More tech terms ↑; novice/generic terms ↓; better photos ↑; casual source ↓. Clamped to [0,1].

4) **Valuation**:
   - **V0** (volume): if card count is detected → assume mostly bulk commons/uncommons and value via `BULK_COMMONS_INFREQUENTS_PER_1000_EUR`.  
     If text mentions “rares” / “mythic”, add conservative rare bulk value via `BULK_RARE_EUR`.
   - **V1** (staples): count coarse mentions (“fetchland”, “triome”, “rhystic study”, “dockside”…) and add conservative values from `STAPLE_VALUES`. (No edition/condition specificity yet.)
   - Apply **uncertainty** and **realizable** discounts: `STATE_UNCERTAINTY_DISCOUNT`, `REALIZABLE_DISCOUNT`.

5) **Final score**:

~~~text
score = α * margin_rel + β * (1 - knowledge) + γ * reputacion + δ * cercania
~~~

We also compute **absolute** and **relative** margin after a resale fee (defaults in config).

---

## CSV output

The exporter writes `score_report.csv` with flattened details so you can audit decisions.

**Columns:**

- `id, fuente, titulo, precio_total_eur, valor_realizable, margen_abs, margen_rel, knowledge_score, score_final, qualifies, url`
- `ignorance, reputacion, cercania`
- `staples_detectados`   (e.g., `triomex1,fetchlandx2`)
- `total_cartas_est`     (sum detected by regex; prefers **title** value when present)
- `v0`, `v1`, `valor_total` (raw valuation layers for review)

> Feel free to extend with more fields from `detalle`.

---

## Wallapop client notes

- **Endpoint**: `GET https://api.wallapop.com/api/v3/search`
- **Required headers**:
  - `Host: api.wallapop.com`
  - `X-DeviceOS: 0`
  - A reasonable `User-Agent`
- **Parameters**:
  - `source=suggester`
  - `keywords=...`
  - Optional `latitude`, `longitude`
  - Optional `time_filter=lastWeek|lastMonth`
  - For pagination, pass `next_page` from previous response `meta.next_page`
- We filter by `location.country_code == "ES"` by default (override with `--any-country`).

**Please respect Wallapop’s ToS/rate limits.**

---

## Tests

Run all tests:

~~~bash
pytest -q
~~~

What we test:
- Text normalization and counting
- Title card-count extraction (numbers, thousands separators, “k” suffix)
- Feature assembly and knowledge score clamping
- V0/V1 valuation math and discounts
- Final score composition
- Wallapop item parsing and CSV export shaping

> Tests are offline and do not hit the network.

---

## Extending to other sources

- Add a new fetcher (eBay, MKM, Vinted…) that returns our `Listing` dataclass.
- Keep **all heuristics** inside `scoring.py`.
- Consider a lightweight image step (future) to detect binders/boxes or high-value frames.

---

## Troubleshooting

- **HTTP 403 / 429**: slow down, rotate queries, or use local/offline mode while iterating.
- **No results**: ensure `--lat/--lon` or use `--nationwide`.
- **Config not loading**: confirm `MTG_CONFIG_FILE` absolute path and that the file is valid Python.
- **Weird CSV values**: check decimals (locale), and verify your custom config multipliers.

---

## Roadmap (short)

- Add optional Redis/SQLite dedupe + history (to detect deltas week to week)
- Smarter staple detection (editions, per-set prices via price APIs)
- Image hints (very light CV)
- Notification channels (email/Telegram/Discord) gated by thresholds
- Simple web UI for browsing ranked lots

---

## Legal

This code is for educational/testing purposes. **Review each marketplace’s Terms of Service** before using, and comply with rate-limits, robots, and local laws.  
MTG, Magic: The Gathering, and related terms are property of Wizards of the Coast / Hasbro.