# User guide

Fundoscope has two pages:

- **The parcel report** (desktop, in English): upload a parcel's boundary and see how it has been
  farmed since 2018.
- **The Pampa de Majes dashboard** (phone, in Spanish): the hectares of each crop in the valley
  this campaign, compared with last year at the same date.

Both are built from free Sentinel-2 satellite images. Fundoscope is a screening tool: it shows
where to look more closely, and it does not replace a legal or agronomic appraisal.

To start the app, see [Run everything with Docker](../README.md#run-everything-with-docker) in the
README. The addresses below assume it runs on this computer on the default port, 8080. The app was
tested in Chrome, Edge, and Firefox, on a desktop and at phone width.

## Words used in this guide

| Word | Meaning |
|---|---|
| Campaign | One agricultural year, from August 1 to July 31, written `2025/26` |
| NDVI | How green and dense the plants are, from about 0.1 for bare soil to above 0.8 for a full canopy. A growing crop passes 0.4 |
| NDWI | How much water the leaves hold (Gao's index, from near- and short-wave infrared). Low or negative for dry soil, higher for a watered canopy |
| Clear date | A satellite date when at least 60 % of the parcel was free of clouds |
| Active area | The share of the parcel whose NDVI passed 0.4 at some point in the campaign: the part that was farmed |
| Confidence | How sure the crop model is, from 0 to 100 %: the crop's average probability over the parcel's pixels |
| Processing units and credits | What Copernicus charges for the images, out of a free allowance of 10,000 a month each |

## The parcel report

Open http://localhost:8080.

### 1. Prepare the parcel file

Fundoscope reads **KML, KMZ, or GeoJSON** files up to 5 MB.

- **Google Earth Pro:** draw the parcel with *Add › Polygon*, then right-click it under *Places*
  and choose *Save Place As…* (KML or KMZ).
- **QGIS:** right-click the layer, *Export › Save Features As…*, format GeoJSON, coordinate system
  EPSG:4326 (WGS 84).

The rules:

- Draw a polygon, not a pin or a path.
- Use longitude and latitude (WGS 84).
- The parcel must be in Peru, from 0.5 ha to 2,000 ha.
- If the file has several polygons, they are joined into one parcel.

### 2. Upload it

Drop the file on the box that says *Drop a parcel boundary here*, or click the box and choose the
file.

- If the file can't be used, the page says why at once, and nothing is stored or downloaded. For
  example: *No polygon found. Draw the parcel as a polygon (not a pin or a path) and export again.*
- Otherwise a progress bar shows what the server is doing. The first analysis downloads 8 years of
  images: in testing it took 1½ to 6½ minutes for small parcels, and about 8 minutes for 500 ha.
- The analysis runs on the server. If you close the page, the parcel will be under *Analyzed
  before* once it is done.

**Analyzed before**, on the start page, lists the stored parcels with their area and the date of
their newest image. Clicking one opens its report in about a second, without downloading anything.
Uploading the same outline again, in any format, downloads only the dates since the last analysis.

### 3. Read the report

**Summary** (top left): the parcel's name, area, and UTM zone.

- *Satellite dates*: how many clear dates were used, and the first and last.
- *Removed*: dates dropped as cloudy, and "cloud dips": one-date drops in NDVI that crops can't
  make, usually haze or shadow the cloud mask missed.
- *Campaigns*: how many campaigns, and how many are complete.
- *Cost*: the Copernicus processing units and credits this parcel has used. *Stored: nothing new
  downloaded* means the report was read from the database.
- If the outline was invalid (for example, it crossed itself), it was repaired, and a note says so.
  Check the drawing.

**Map** (top right): the parcel over satellite imagery.

- Inside the Pampa de Majes, *Neighbor ring (50 m–2 km)* shows the farmland it is compared with.
- Within 10 km of an aquifer with a well ban, *Aquifers under the well ban* shows its outline.

**Crop by campaign**: one tile per campaign, with the predicted crop and the confidence.

- The five classes are alfalfa, avocado, grape, other annual crops, and fallow/bare. The colors
  match the valley map, and the crop's name is always written.
- Below 60 %, the confidence is marked *uncertain*. Read those crops as a guess.
- The campaign in progress says *Too early to tell*: the model needs all 12 months.
- A tile with a flag names it. Click the name to go to the flags.

**Vegetation (NDVI) and canopy water (NDWI) since 2018**: the two indices over time. The shaded
bands are the campaigns. Hover over the chart to read the values of a date.

- A crop shows as a rise and a fall in NDVI; two humps in one campaign usually mean two crops.
- Avocado stays green all year, and alfalfa too, with a dip at each cutting. A vineyard drops
  after each pruning and greens up again.
- A field left idle stays low, around 0.1 to 0.2.

**Campaign by campaign**: one row per campaign.

| Column | Meaning |
|---|---|
| Peak NDVI | The highest NDVI of the campaign |
| Mean NDVI, Mean NDWI | The averages over the campaign |
| Integrated | The area under the NDVI curve above 0.1 (NDVI × days): how much green there was over the whole campaign |
| Active area | The share of the parcel that was farmed |
| Clear dates | How many clear dates the campaign had |
| Coverage | The share of the campaign covered by data. Gaps of more than 30 days without a clear date are left empty, not filled in |
| Status | *Complete* or *In progress* |

**Flags**: what stands out in the parcel's history. Click *Why?* under a flag to see the values
behind it, the thresholds, and the campaign's clear dates.

| Flag | When it is raised |
|---|---|
| Possible abandonment | The active area fell below half of the parcel's usual (the median of its earlier campaigns) |
| Crop change | The predicted crop changed from one campaign to the next, with both predictions at least 60 % sure. *Perennial removed*, *established*, or *replaced* say when grape or avocado is involved |
| Unusual campaign | The integrated NDVI is more than 2.5 robust standard deviations from the parcel's other campaigns (needs at least 4 complete campaigns) |
| Underperforming | The parcel was less green than 90 % of the farmland around it (Pampa de Majes only) |
| Low data | Fewer than 15 clear dates, so the campaign's values are less reliable |

*No flags* means nothing unusual in the parcel's own history. It does not mean the parcel was
checked on the ground.

**Compared with the farmland around it** (Pampa de Majes only): the current campaign and the two
before it, against the farmland 50 m to 2 km around the parcel.

- The light bar holds the middle 80 % of the neighbors, the darker bar the middle 50 %, the tick is
  the median neighbor, and the dot is the parcel.
- The text says where the parcel falls, from *Below 90 % of its neighbors* to *Greener than 90 % of
  its neighbors*.
- Outside the Pampa de Majes, the section says the comparison is only available there.

**Groundwater restrictions**: the share of the parcel over the Ica, Villacurí, and Lanchas
aquifers, where the national water authority (ANA) bans new wells, and the resolutions that apply.
The aquifer outlines are approximate and are marked so. Confirm with ANA before relying on them.

### 4. Save it as a PDF

Click **Download PDF** under the summary. In one or two seconds it saves the report with the map as
shown on screen, the crops, the chart, the table, the flags with their values, the neighbor
comparison, and the groundwater check. Every value is the same as on the page.

To analyze another parcel, drop its file on *Analyze another parcel*.

## The Pampa de Majes dashboard

Open http://localhost:8080/valle/majes, on a phone or a computer. The page is in Spanish.

**Top of the page**

- *Campaña 2026/27 (agosto al 9 dic.)*: the campaign counted, and the period counted so far.
- *Actualizado*: the day the count was made. *Imagen más reciente*: the date of the newest image in
  it.

**Mapa de cultivos** (crop map): one crop at a time, over satellite imagery.

- Tap a crop in the list below to show it on the map.
- The pale gray is the rest of the farmland (*Otras tierras de cultivo*).
- *Mostrar* shows or hides the crop layer.

**Hectáreas por cultivo** (hectares per crop): one row per crop.

- The large number is this campaign's hectares so far.
- The line under it gives the change from the previous campaign at the same date (▲ more, ▼ less),
  and *antes*, the hectares then.
- In the small chart, the dot is this campaign, the dark tick the previous one, and the thin bar the
  corrected range. Each row has its own scale, so compare a row's marks with each other, not the
  rows' lengths.
- *Rango corregido (95 %)* is the range after adjusting for the model's known mistakes. In the
  December counts, the ranges of grape and other annual crops don't contain their mapped numbers:
  the model takes some vineyards for annual crops, so the true grape area is probably above the
  map's.
- *Sembrado, aún no identificable* (planted, not yet identifiable) are fields sown recently, whose
  crop can't be told yet. They have no range because a rule counts them, not the model.

**Campañas completas** (complete campaigns): the hectares of the last two whole campaigns.

**Cómo leer estas cifras** (how to read these figures): the same explanation, in Spanish, on the
page.

The labels in English:

| On the page | In English |
|---|---|
| Alfalfa | Alfalfa |
| Palta | Avocado |
| Uva | Grape |
| Otros cultivos anuales | Other annual crops |
| Sin cultivo (descanso) | Fallow/bare |
| Sembrado, aún no identificable | Planted, not yet identifiable |
| Tierras de cultivo | Farmland |

**How much to trust it:**

- These are satellite estimates, not a census.
- Early in a campaign the counts change from week to week as new images come in. A change of a few
  percent between campaigns should not be read as real.
- The partner, who farms in the Pampa, estimates about 3,000 ha of grape. The map shows about half
  of that; the corrected range reaches it.
- Less surely, the partner puts avocado at 500 to 1,000 ha. The map shows more, about 1,260 ha,
  and the corrected range doesn't reach down to it, so avocado may be overcounted.

## For the operator

The dashboard shows the last count saved in the database; nothing on it calls Copernicus. To update
it, run the valley refresh once a week from the repository root:

```
docker compose exec app fundoscope valley refresh majes --dry-run
docker compose exec app fundoscope valley refresh majes --used-credits <credits used this month>
```

- `--dry-run` says what would be downloaded, without spending anything.
- `--used-credits` is what the account has already used this month: the openEO credits on the
  Billing tab of the openEO Algorithm Plaza. The refresh stops before the month's use reaches 80 %
  of the free 10,000.
- A weekly refresh takes about 10 minutes and 60 to 130 credits. Don't restart the app while it
  runs. If it stops, run it again: it continues where it stopped.

Each new parcel analysis uses about 22 processing units and about 60 openEO credits from the same
free allowance; reopening a stored report costs nothing.

## Limits

- **The crop model learned the Pampa de Majes.** 162 of its 166 training parcels are there. On the
  rest of the coast, most of its predictions are uncertain.
- **It knows five classes.** A crop outside them (mango, citrus, asparagus, blueberry, sugarcane,
  rice) is given one of the five, usually with low confidence.
- **It often takes vineyards for "other annual crops"**, including the partner's vineyard used in
  the final test. Check grape parcels another way.
- **An idle field can look active** if the previous crop was still green in August, when the
  campaign starts. Then the abandonment flag is missed.
- **The coast is cloudy from June to November**, so coastal parcels often have *Low data* in those
  months.
- **The aquifer outlines are approximate**, from an older ANA map.

What was measured, and how well each requirement was met, is in the
[evaluation report](evaluation_report.md).
