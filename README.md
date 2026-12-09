# Fundoscope
Fundoscope will turn usable Copernicus satellite data into: A live crop count for a valley: the hectares of each crop in the ground this campaign compared with past campaigns. It will be updated weekly. And, a multi-year history for any single parcel, so a fundo can be screened before anyone pays for a detailed appraisal.

> **Status:** senior project in progress (September – December 2026). Pilot regions: Ica, La Libertad, and Piura, Peru.

## What it will do

- **Valley crop monitor:** classifies every farmed pixel in a pilot valley from Sentinel-2 imagery and reports the hectares of each crop for the current campaign (August–July) against previous ones, with error ranges. Refreshed weekly. Mobile-friendly, with Spanish labels.
- **Parcel report:** upload a parcel boundary (KML or GeoJSON) and get its history since 2018: NDVI/NDWI per campaign, % of the area actively farmed, likely crop per campaign, abandonment and crop-change flags, a comparison with neighboring farmland, and a check against aquifers under a groundwater ban.

## Stack

Python 3.12 · FastAPI · PostgreSQL + PostGIS · GeoPandas / Shapely / pyproj · Copernicus Data Space Ecosystem (Sentinel Hub Statistical API, openEO) · scikit-learn / PyTorch · React + Vite + MapLibre GL JS + Recharts + jsPDF · Docker · Google Cloud Run

## Repository layout

```
backend/            Python package (src/fundoscope) and tests
  src/fundoscope/
    ingest/         parcel upload and validation
    sentinel/       Copernicus data access
    timeseries/     cleaning, campaigns, metrics
    ml/             crop classification
    analysis/       flags, neighbors, water check, report
    valley/         valley crop monitor
    pipeline/       end-to-end jobs that combine the modules above with I/O
    api/            REST API and job worker
    db/             models and migrations
frontend/           React web app (prototype: parcel history)
notebooks/          exploration notebooks (outputs stripped)
docs/               requirements, architecture, evaluation
Dockerfile          the app image (API, worker, built web app)
docker-compose.yml  PostGIS and the app
```

Module boundaries, dependency rules, and the per-module checklist are in [docs/architecture.md](docs/architecture.md). The dependency rules are enforced in CI with `lint-imports`.

## Development setup

Requirements: [uv](https://docs.astral.sh/uv/), Node.js 20.19+ or 22.12+, Docker, Git.

1. Copy `.env.example` to `.env` and add your Copernicus Data Space OAuth client ID and secret.
2. Start the database (host port 5433):
   ```
   docker compose up -d db
   ```
3. Install and check the backend:
   ```
   cd backend
   uv sync
   uv run nbstripout --install   # once per clone: strips notebook outputs on commit
   uv run fundoscope check-db
   uv run fundoscope db upgrade     # creates or updates the tables (run again after each pull)
   uv run fundoscope check-cdse
   uv run pytest
   uv run lint-imports
   ```
   The `db` tests create their own `fundoscope_test` database on the same server; without a running database they are skipped. `uv run fundoscope db tables` lists the tables with their rows and spatial indexes.
4. Run the API (http://localhost:8020/docs); it also runs the background worker that
   analyzes parcels:
   ```
   uv run uvicorn fundoscope.api.main:app --reload --port 8020
   ```
   With `--reload`, saving a backend file restarts the server, and an analysis running at
   that moment is marked failed (start it again: it resumes from what is stored).
5. In a second terminal, install and run the web app (http://localhost:5180; it forwards `/api` to the API on port 8020):
   ```
   cd frontend
   npm install
   npm run dev
   ```

## Run everything with Docker

The demo runs the whole stack in two containers: PostGIS and the app (the API, its background worker, and the built web app). Requirements: Docker with Compose, and a `.env` with the Copernicus client (setup step 1). From the repository root:

```
docker compose up -d --build
```

Then open http://localhost:8080 (the valley dashboard is at http://localhost:8080/valle/majes, the API docs at http://localhost:8080/docs). The app brings the database tables up to date when it starts. The credentials are read from `.env` when the container starts and never go into the image; `data/` (labels, pixels, the valley's images) and `models/` stay on the host and are mounted into the container, so the image holds only code. The commands below run inside the app container the same way, for example:

```
docker compose exec app fundoscope valley refresh majes --dry-run
docker compose logs -f app
docker compose down          # stops both; the database keeps its data in a Docker volume
```

`APP_PORT` in `.env` changes the port (8080 by default).

## Usage

### Web app

With the database, the API, and the web app running (setup steps 2, 4, and 5), open http://localhost:5180 and drop a KML, KMZ, or GeoJSON parcel. The analysis runs on the server as a background job, and the page shows its progress. The first run downloads the parcel's history from Copernicus (about a minute and a half for a small parcel) and stores the parcel, its daily statistics, and its campaign results in PostGIS. Dropping the same outline again (in any file format) downloads only the dates since the last analysis, and a stored parcel can be reopened from the list on the start page with no satellite request at all. The data survive restarting the whole stack. The page shows the parcel on satellite imagery, the predicted crop of each campaign with the model's confidence (colored as on the valley map), the NDVI and NDWI curves since 2018, the campaign table with the % of the area actively farmed, and the flags, each with a "Why?" that lists its values, thresholds, and clear satellite dates. For a parcel inside the Pampa de Majes (once the valley is counted, below), it also compares the current campaign and the two before it with the farmland 50 m to 2 km around the parcel: each campaign's mean NDVI gets a band among its neighbors (below p10 to above p90), below p10 is flagged "underperforming", and the ring can be shown on the map. The comparison reads the valley's saved composites, so it costs nothing; outside the Pampa the page says it is only available there. Every report also checks the aquifers where ANA bans new wells (Ica, Villacurí, and Lanchas): the share of the parcel over each, the resolutions that apply (R.J. N° 330-2011-ANA and R.J. N° 0076-2025-ANA), and their outlines, which can be shown on the map. The outlines are approximate (see the data sources below); the check uses only the parcel's outline, so it costs nothing either.

**Download PDF** (under the parcel's summary) saves the report as a PDF in about a second: the map as it is shown (with a scale bar), the crop of each campaign, the NDVI chart, the campaign table, the flags with their values, the neighbor comparison, the groundwater check, and the attribution and disclaimer on every page. It is built in the browser from the report on screen, with the same texts, so every value matches the page; the PDF code loads only on the first click.

The same steps work through the API (try them at http://localhost:8020/docs): `POST /api/parcels` stores a parcel file and returns its id (422 with the reason for an unusable file, 413 over 5 MB); `POST /api/parcels/{id}/analyses` queues an analysis and answers at once with a job; `GET /api/jobs/{id}` shows the job going from `queued` to `running` (progress 0 to 100, with what it is doing) to `done` or `failed` (with the reason in plain language, e.g. when Copernicus is down); and `GET /api/parcels/{id}/history` returns the report, whose cost adds up all the parcel's analyses. The worker runs one analysis at a time inside the API process.

The valley crop monitor is at http://localhost:5180/valle/majes, in Spanish and made for a phone. It shows the latest count saved by `fundoscope valley refresh majes` (below): the crop map over satellite imagery (the farmland, and one crop at a time: tap a crop in the list), and the hectares of each crop this campaign against the previous campaign at the same date, with the change and the corrected 95 % range. `GET /api/valleys/majes` reads the count from PostGIS and the map images from `data/valley/majes/maps/`; nothing on the page calls Copernicus.

### Command line

A parcel's campaign-by-campaign history (2018 to today) from a KML, KMZ, or GeoJSON file:

```
cd backend
uv run fundoscope history path/to/parcel.kml
```

It prints the campaign table and saves `campaigns.csv`, `observations.csv`, `series.csv`, and an NDVI chart to `data/private/history/<parcel>/` (git-ignored). A full 8-year history of a small parcel costs about 20 Copernicus processing units (the free tier gives 10,000 per month). Add `--active-area` for the % of the area actively farmed per campaign; it downloads monthly composites through openEO and costs about 60 more openEO credits (also 10,000 free per month). Once the crop model is trained (`fundoscope model train`, below), the same composites also give the predicted crop of each complete campaign and the model's confidence; a campaign still in progress has no crop yet. The web app shows the crops as a timeline above its chart. For a parcel inside a counted valley, it also prints the neighbor comparison; that needs the database (where the valley counts are), and without it the comparison is skipped.

Both the command and the web app list the flags of the parcel's own history, each with the values behind it: possible abandonment (a campaign's active area below half of the parcel's earlier median), crop change (both predictions at least 60 % sure; perennials removed or established are named), unusual campaign (integrated NDVI more than 2.5 robust standard deviations from the parcel's other campaigns), and low data (fewer than 15 clear dates).

Check the labeled training parcels before spending any satellite quota on them:

```
uv run fundoscope labels check
```

It reads `data/labels/labels.gpkg` (git-ignored), counts the parcels per region and crop class, and lists what still has to be fixed.

Each label has a `source`. Most come from Street View (`photo`, evidence `SV YYYY-MM <stage> <link>`). Fallow/bare labels may also come from satellite images (`satellite`, evidence `SAT YYYY-MM bare <link to a map pin>`), because idle fields next to Street View roads are rare; the report counts them apart. Both train the model. The partner's field records (`field`) are kept for the final test.

Then download the training pixels of every label (monthly composites through openEO, about 7 credits per parcel and campaign):

```
uv run fundoscope labels extract --dry-run
uv run fundoscope labels extract --used-credits 1200
```

`--used-credits` is what your account already used this month: the openEO credits on the Billing tab of the [openEO Algorithm Plaza](https://marketplace-portal.dataspace.copernicus.eu/billing), not the processing units on the Sentinel Hub dashboard; the run stops before the month's usage reaches 80 % of the free 10,000 credits. Add `--cap N` to spend at most N credits. Each parcel and campaign is saved to `data/features/pixels/` (git-ignored) as soon as it finishes, so running the command again continues where it stopped.

Once every pixel is saved, the same command compares each label with its NDVI curve (the median of its pixels, August to July) and lists the ones that don't fit their crop: a fallow/bare campaign where a crop grew (NDVI above 0.4), a crop that was never green, or trees, alfalfa, or grape near bare soil (NDVI below 0.25) for longer than they should be. Review each one in QGIS: correct its crop or campaigns, delete it, or keep it and write `NDVI ok: <your reason>` in its notes. Run `uv run fundoscope labels extract` again to see what is left; when nothing is left to download, it needs no `--used-credits` and spends no credits. It exits with 0 only when every mismatch was reviewed.

Then train the crop model:

```
uv run fundoscope model train --report ../docs/eval/rf_cv.md
```

It compares a few Random Forest settings by 5-fold cross-validation grouped by parcel (every fold is scored on parcels the model never saw), refits the best one on all training parcels, and saves `rf_v1.joblib`, `model_card.json`, and the report `rf_cv.md` to `models/` (git-ignored). It takes about a minute per setting. With the chosen setting it then trains the season-to-date models for the valley count: one per campaign length, from August alone to August-June, saved in `models/season/` (about 3 minutes in all). Their scores by month are in the same report. It refuses to train while a label check or an NDVI mismatch is pending. The field-verified parcels are never used here: they are scored once, with the final model. The latest report is [docs/eval/rf_cv.md](docs/eval/rf_cv.md).

Once the model is frozen (in Week 12), score it on the partner's field-verified parcels:

```
uv run fundoscope model final-test --dry-run
uv run fundoscope model final-test --used-credits 1200 --report ../docs/eval/final.md
```

It downloads the labeled campaigns of the field-verified labels (`source = field`; about 7 openEO credits each) into `data/features/field/`, keeping every pixel at least 15 m inside the parcel, and predicts each campaign as the parcel report does. It prints each campaign with the partner's crop and the prediction, then the accuracy with its 95 % interval (Wilson), the F1 per class, and the macro-F1; the report adds the confusion matrix. A campaign still in progress is not scored. The result is saved in `models/final_test.json` with the SHA-256 of the model file. Running the command again only prints the saved result (and rewrites the report from it), and says if the model has changed since; `--again` scores once more, and the report lists every scoring, so the field-verified parcels can't quietly become a tuning set.

To compare the Random Forest with a lightweight temporal Transformer (FR-16):

```
uv run --group transformer fundoscope model compare --report ../docs/eval/model_comparison.md
```

It cross-validates both models on the training pixels of the saved model (checked against the fingerprint in its model card) with the same grouped folds, three times each with different seeds, and prints the macro-F1, the F1 per class, the training time per fold, the prediction time per 1,000 pixels, and the size of each. The forest stays the crop model unless the Transformer's macro-F1 is at least 0.03 higher. It runs on the CPU in about 10 minutes on a 24-core laptop, almost all of it training the Transformer (15 times, about 40 s each); no GPU is needed. PyTorch (its CPU build, about 200 MB) is an optional dependency group: `--group transformer` installs it on first use, a plain `uv sync` removes it again, and the Docker image doesn't include it. The latest comparison is [docs/eval/model_comparison.md](docs/eval/model_comparison.md).

Then count the crop hectares of the valley (the Pampa de Majes; its area of interest, drawn in QGIS, is `data/valley/majes/aoi.geojson`):

```
uv run fundoscope valley refresh majes --dry-run
uv run fundoscope valley refresh majes --used-credits 1500
```

It cuts the area into tiles of about 70 km², downloads the monthly composites it doesn't have yet, and keeps them in `data/valley/majes/` (git-ignored). The first run downloads three campaigns and ESA WorldCover (about 55 openEO requests, 385 credits, and two hours). Later runs download only the month in progress and the same days one year earlier (about 18 requests and 15 minutes a week). The farmland is every pixel whose NDVI passed 0.4 in one of the three campaigns, minus towns and water (WorldCover). Each farmland pixel is classified four times: this campaign so far with the season-to-date model of its months, the previous campaign at the same date with the same model, and the two previous campaigns whole. In a campaign in progress, an unsure pixel (top probability below 0.5) whose NDVI is rising from bare soil counts as "planted, not yet identifiable". It prints the hectares per class with 95 % ranges from the cross-validated confusion matrix (Olofsson et al., 2014) and the comparison with last year, and saves them in PostGIS (`valley_runs`, one row per run, with the area of interest in `valleys`), with a class map per count and the dashboard's images in `maps/` (the class maps are NetCDF and open in QGIS). The database must be running: the command checks it before downloading anything. A run stopped by the credit cap or by failures counts nothing; run it again to continue. The first run saves the tile grid in `grid.json`: you can redraw the area of interest later without downloading again, as long as it stays inside that grid.

## Data sources and attribution

- Contains modified Copernicus Sentinel data [2018–2026], processed through the Copernicus Data Space Ecosystem.
- ESA WorldCover 10 m 2021 v200 (CC BY 4.0).
- Aquifer restrictions: Autoridad Nacional del Agua (ANA), R.J. N° 330-2011-ANA and R.J. N° 0076-2025-ANA. The outlines in `backend/src/fundoscope/analysis/aquifers.geojson` are approximate: ANA's official map of the ban (geosnirh.ana.gob.pe) refuses connections from outside Peru, so they come from ANA's aquifer map (`Acuifero.shp`, 2014, from the copy distributed by [GEO GPS Perú](https://www.geogpsperu.com/2018/07/mapa-de-acuiferos-ana-descargar.html)). That map has no Lanchas polygon, so Lanchas is its Pisco aquifer on the left bank of the Pisco river, as R.J. N° 330-2011-ANA describes it; the river is from OpenStreetMap (© OpenStreetMap contributors, ODbL). `backend/scripts/build_aquifers.py` rebuilds the file.
- Field-verified parcels are private and are not included in this repository.

## Author

Jaime Gutierrez, BYU-Idaho CSE 499 Senior Project.
