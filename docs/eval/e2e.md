# End-to-end run (T12.1)

The plan's test: at least 10 parcels (at least 3 per region) and the valley, through the app as
deployed, fixing bugs only. Run on 2026-12-09 on the Docker app (`docker compose`, commit 3ecd24c
plus the two fixes below).

## What was run

- **13 parcels.** 12 test squares of 1 to 4 ha over public farmland, 3 per region
  (`docs/eval/e2e_parcels.geojson`), placed on fields seen on Esri imagery. Their descriptions
  come from the imagery only; none was checked on the ground. The 13th is ARE-0179, a Majes parcel
  labeled fallow in 2025/26 (from the training labels), for the flags.
- **Each parcel** was uploaded through the API by a script, one at a time, and its analysis was
  started and followed to the end. Each report was then opened in headless Chrome from the
  "Analyzed before" list, and its PDF was downloaded with the page's button.
- **The three invalid demo files** (a KML with only a pin, a 0.2 ha polygon, and a GeoJSON in
  UTM coordinates) were uploaded through the API. The pin and the 0.2 ha polygon were also
  uploaded through the page's own upload box.
- **The valley dashboard's API** (`/api/valleys/majes`).

## Results

| Parcel | Region | Area | First analysis | Reopen | PDF | Flags | Groundwater |
|---|---|---:|---:|---:|---:|---|---|
| MAJ-1 | Majes | 1.00 ha | 390 s | 0.65 s | 1.7 s | underperforming (2025/26) | none |
| MAJ-2 | Majes | 1.00 ha | 136 s | 1.12 s | 1.5 s | none | none |
| MAJ-3 | Majes | 1.00 ha | 163 s | 1.33 s | 1.6 s | none | none |
| ARE-0179 | Majes | 1.16 ha | 82 s | 0.77 s | 1.5 s | possible abandonment, crop change, anomalous campaign, underperforming (2025/26); underperforming (2026/27) | none |
| ICA-1 | Ica | 4.00 ha | 133 s | 0.31 s | 1.4 s | anomalous campaign (2023/24, 2024/25, 2025/26); low data (2026/27) | Ica, 100 % |
| ICA-2 | Ica | 2.56 ha | 151 s | 0.22 s | 1.4 s | anomalous campaign (2022/23); low data (2026/27) | Villacurí, 100 % |
| ICA-3 | Ica | 1.96 ha | 124 s | 0.19 s | 1.4 s | anomalous campaign (2022/23); low data (2026/27) | Lanchas, 100 % |
| LLI-1 | La Libertad | 1.00 ha | 100 s | 0.18 s | 1.2 s | low data (2026/27) | none |
| LLI-2 | La Libertad | 4.00 ha | 124 s | 0.18 s | 1.1 s | low data (2026/27) | none |
| LLI-3 | La Libertad | 3.24 ha | 121 s | 0.18 s | 1.4 s | low data (2026/27) | none |
| PIU-1 | Piura | 2.25 ha | 127 s | 0.24 s | 1.6 s | none | none |
| PIU-2 | Piura | 4.00 ha | 121 s | 0.18 s | 1.3 s | low data (2026/27) | none |
| PIU-3 | Piura | 2.25 ha | 121 s | 0.18 s | 1.3 s | anomalous campaign (2020/21, 2024/25, 2025/26); low data (2026/27) | none |

"First analysis" runs from upload to the finished report. "Reopen" runs from the click in
"Analyzed before" to the report on screen. "PDF" runs from the click on the PDF button to the
saved file.

- **Speed: passed.**
  - First analyses took 82 to 390 s, against a limit of 10 minutes.
  - Reopening took 0.18 to 1.33 s, against a limit of 3 s. The first report opened after
    restarting the app took 2.59 s, because the server still had files to load. Reopened again
    after that, the same report took 0.5 s.
  - PDFs took 1.1 to 1.7 s, against a limit of 10 s.
- **Report contents: passed.** Every report has every section (crop by campaign, chart, campaign
  table, flags, neighbors, groundwater) and the attribution and disclaimer. Every flag shows the
  values behind it: checked in the PDFs of ARE-0179 (four kinds of flag) and ICA-1 (low data, the
  fifth). No page logged an error to the browser console.
- **Region notes: passed.**
  - Outside Majes, the neighbor comparison says it is only available in the pilot area (FR-08).
  - The three Ica squares fall 100 % in the Ica, Villacurí, and Lanchas aquifers, with the
    resolutions and the approximate outlines on the map and in the PDF (FR-10).
  - The other squares say they are not over a banned aquifer.
- **Invalid files: passed.** All three were refused at once (0.01 to 0.04 s) with the reason, and
  nothing was stored. The page showed the same messages:
  - "No polygon found. Draw the parcel as a polygon (not a pin or a path) and export again."
  - "The parcel is 0.20 ha; the minimum is 0.5 ha (smaller fields contain too few 10 m satellite
    pixels)."
  - "The GeoJSON uses the coordinate system 'urn:ogc:def:crs:EPSG::32718'. Export it in WGS84
    (EPSG:4326, longitude/latitude) and upload again."
- **Valley: passed.** The API answered in 0.01 s with the count of Dec 7 (as of Dec 5, images to
  Nov 29, 16,141 ha of farmland).
- **Cost.** 21.3 to 22.1 processing units and 63 credits per parcel, except PIU-1 with 41.5
  units. That is 304.1 processing units and 819 credits in all, 8 % of the month's 10,000 free
  credits. PIU-1 had 1,246 satellite dates against about 650 for the others, probably because it
  lies where two Sentinel-2 orbits overlap, so it is imaged twice as often.

## Bugs found and fixed

1. **"There is no such parcel" right after an upload.** The first try at LLI-2 failed with it.
   - **Cause:** FastAPI (0.142) commits a request's database session after the answer is sent.
     The page starts the analysis as soon as the upload answers, and if that request arrived
     first, the parcel wasn't saved yet. It happened at random, in the page as well.
   - **Fix:** the session now commits before the answer (`Depends(..., scope="function")`,
     FastAPI 0.121 or later).
   - **Test:** `test_the_upload_is_committed_before_the_answer_is_sent` fails without the fix.
2. **Long parcel names in the PDF.**
   - **Problem:** in the footer, a name over about 24 characters ran into the attribution; in the
     page-1 header, a name over about 50 characters would run off the page.
   - **Fix:** the footer now shortens the name with "...", and the header wraps it. Checked with
     ARE-0179's 33-character name and a 120-character test name.

## Observations (not bugs)

- **"Low data" in the campaign in progress, on the coast only.** From Aug 1 to Dec 9, the coastal
  squares had 5 to 15 clear dates against 34 or 35 in Majes, which lies inland at about 1,400 m.
  The flag is raised below 15, so only PIU-1 (15) escaped it. The coast is cloudy from June to November (the garúa), so the flag is right. It
  will go away as the campaign gets more clear dates.
- **Crops the model doesn't know.**
  - PIU-3 lies in a tree orchard in San Lorenzo, where mango is the main crop (not checked on the
    ground). The model has no mango class, and its answer jumps between alfalfa, grape, and
    avocado at 30 to 56 % confidence.
  - ICA-1 is also a tree orchard; the model calls it "other annual crops" at 44 to 57 %.
  - These belong with the model's limits in the evaluation report; they are not something to
    fix now.
- **ARE-0179's crop isn't evidence of accuracy.** Its "fallow/bare, 100 %" for 2025/26 is right,
  but the crop model was trained on that label. The abandonment flag comes from the active area,
  which doesn't use the crop model.
- **Rate-limit warnings in the server log.** When Copernicus answers "429 Too Many Requests", the
  openEO library logs "Failed to parse API error response". The request is retried and works, so
  this is noise only.
- **Before a demo, open one report once after starting the app**, so the 2.6 s first load doesn't
  happen in front of the audience.
