# Evaluation report

Fundoscope, CSE 499 senior project. Measured up to December 16, 2026. **Draft:** the items marked
*open* still need a person to check them and will be filled in before delivery.

This report says what was asked for, what was measured, and what falls short. The requirements
and their success measures are those of the submitted requirements specification (November 1, 2026).

## Summary

- **Must-have requirements (18):** 14 met, 2 partly met, 1 not met, and 1 open until the partner
  finishes a check.
- **Stretch requirements (5):** 3 delivered (groundwater check, Transformer comparison, PDF export)
  and 2 not done (public deployment, growth cycles).
- **The crop model scores 0.94 macro-F1 in cross-validation** (required 0.65, target 0.75), but it
  got only **2 of 4** field-verified campaigns right. It is wrong on the demo parcel, a vineyard,
  and says so with a low confidence. The two results are explained together
  [below](#the-crop-model).
- **The model is a model of the Pampa de Majes.** 162 of its 166 training parcels are there. On the
  coast (Ica, La Libertad, Piura) its answers should not be relied on.
- **The valley's hectares are estimates; grape looks undercounted, and avocado may be
  overcounted.** The partner puts grape at about 3,000 ha; the map shows 1,417 ha, and the
  corrected range is 1,776 to 3,078 ha. Less surely, the partner puts avocado at 500 to 1,000 ha;
  the map shows 1,259 ha.

## How it was evaluated

| Method | What it covers | Where |
|---|---|---|
| Automated tests | 704 tests, all passing on December 12 with the database running; they cover 99 % of the backend's lines and never call Copernicus | `backend/tests/` |
| Cross-validation | The crop model, 5 folds grouped by parcel | [rf_cv.md](eval/rf_cv.md) |
| Final test | The frozen crop model on the partner's field-verified parcels | [final.md](eval/final.md) |
| Checks against other software | Areas and aquifer shares against QGIS, NDVI against Copernicus Browser | [spec_checks.md](eval/spec_checks.md) |
| End-to-end run | 13 parcels in 4 regions, 3 invalid files, and the valley, on the app as deployed | [e2e.md](eval/e2e.md) |
| People | Two first-time users (December 16) and the partner's review | The users: FR-12 below. The partner: [What the partner said](#what-the-partner-said); the farmed and idle campaigns are [still open](#still-open) |

## Results by requirement

### Must have

| ID | Requirement | Result | Evidence |
|---|---|---|---|
| FR-01 | Upload and validate a parcel | **Met** | Three areas within 0.14 % of QGIS (limit 1 %); invalid files refused with the reason, in 0.04 s or less, with no satellite request |
| FR-02 | Store parcels and results | **Met** | Stored reports reopen in 0.2 to 1.3 s, and 2.6 s for the first one after a restart (limit 3 s), with no satellite request; spatial index on both tables with geometry |
| FR-03 | Daily Sentinel-2 statistics | **Partly met** | Every date since August 2018. About 22 processing units per parcel (limit 30), but 41.5 for one of the 13 parcels (PIU-1), see [below](#what-falls-short) |
| FR-04 | NDVI and NDWI per date | **Not met** | Both formulas pass their unit tests. Against Copernicus Browser, two of three dates are within ±0.03; the third is off by 0.033, see [below](#what-falls-short) |
| FR-05 | Summarize each campaign | *Open* | Metrics equal hand-computed values in the tests. The partner still has to confirm which campaigns were farmed or idle |
| FR-06 | Classify the crop | **Met** | Macro-F1 0.94 on 166 labeled parcels; field-verified accuracy reported: 2 of 4. The 22 fallow labels come from satellite images, see [Differences](#differences-from-the-specification) |
| FR-07 | Flag possible abandonment | **Met** | Raised on a parcel labeled fallow (ARE-0179: 0 % active in 2025/26); not raised on the steady ARE-0001. One known miss, see [Known limits](#known-limits) |
| FR-08 | Compare with neighbors | **Met** | Bands for three campaigns of ARE-0001 at no extra cost; the "only in the pilot area" note outside Majes |
| FR-09 | Flag anomalous campaigns | **Met** | Unit tests of both thresholds; "unusual campaign" and "low data" raised on real parcels with their values |
| FR-11 | Interactive map | **Met** | Passed in Chrome 158, Edge 158, and Firefox 162, on desktop and at phone width: the map opens on the parcel with its credit, zoom buttons, and scale bar, and the neighbor ring shows and hides. In Firefox, checked by hand on December 16, also the rest of the report, the aquifer outlines, and the PDF |
| FR-12 | Parcel report page | **Met** | Every section present; first analysis in 82 to 390 s, and 8.3 min for 500 ha (limit 10 min). On December 16, two people who had not seen the app went from upload to report without help |
| FR-13 | REST API with background jobs | **Met** | The job ID came back in 0.14 s or less (limit 1 s); analyses show their progress; a failed one ends with a readable error and the API keeps working; rate-limit answers were retried in the end-to-end run |
| FR-14 | Count crop hectares in the valley | **Partly met** | 553 km² area of interest (limit 600); classes add up to the farmland; the two weekly refreshes took about 9 and 11 minutes (limit 60) and recorded 63 and 126 credits, but they started late, see [below](#what-falls-short). The partner's review: the map looks good; grape undercounted, avocado probably overcounted, alfalfa not known, see [below](#what-the-partner-said) |
| FR-15 | Valley dashboard in Spanish | **Met** | Map complete in 2.84 s or less on Fast 4G (limit 3 s); no horizontal scrolling at 375 px; every label in Spanish (the map buttons' tooltips were still in English until December 12) |
| FR-23 | Monthly cloud-free composites | **Met** | 7 credits per campaign of a small parcel (limit 10); months with no clear image stay empty |
| FR-25 | Track processing costs | **Met** | Every report shows its cost. Stopping at the cap and resuming is checked by automated tests with a low cap |
| FR-26 | History from the command line | **Met** | Table and four files saved to a folder git ignores; an invalid file costs nothing |
| FR-27 | Flag crop changes | **Met** | Raised on ARE-0179 with both confidences at 0.6 or more; "perennial removed" and "established" are covered by unit tests |

### Stretch

| ID | Requirement | Result | Evidence |
|---|---|---|---|
| FR-10 | Groundwater restrictions | **Met** | Shares within 0.01 points of QGIS on three test parcels (limit 1 point). The outlines are approximate and labeled so |
| FR-16 | Transformer comparison | **Met** | Transformer 0.961, Random Forest 0.939. The gain (0.022) is under the 0.03 set in advance, so the forest stays. [Comparison](eval/model_comparison.md) |
| FR-19 | Report as a PDF | **Met** | Saved in 0.9 to 1.7 s (limit 10 s); all 45 values on the page of ARE-0001 were found in its PDF |
| FR-17 | Public deployment | Not done | The app runs locally with Docker, which the specification says does not count |
| FR-24 | Grape growth cycles | Not done | The check needs the vineyard's pruning dates, which were not available |

## The crop model

A Random Forest reads the 12 monthly images of a campaign and gives each parcel one of five
classes: alfalfa, avocado, grape, other annual crops, and fallow/bare.

| | Cross-validation | Final test |
|---|---|---|
| Parcels | 166, labeled from Street View and satellite images | 3, verified in the field by the partner |
| Parcel-campaigns | 192 | 4 |
| Score | Macro-F1 0.94 | 2 of 4 right (95 % interval 15 % to 85 %) |

| Class | F1 in cross-validation |
|---|---:|
| Fallow/bare | 0.98 |
| Avocado | 0.96 |
| Other annual crops | 0.96 |
| Alfalfa | 0.91 |
| Grape | 0.90 |

**What the final test shows.** Both paprika campaigns were right at 80 % confidence. Both grape
campaigns of ARE-0001 were wrong ("other annual crops" at 48 and 49 %). Four campaigns are too few
to say how accurate the model is, but they do show that 0.94 can't be taken as its accuracy on any
field. In the app, all eight complete campaigns of ARE-0001 come out as "other annual crops" at 39
to 55 %, and the report marks each one "uncertain". The model was not changed after this test, since
that would have used the test parcels for tuning.

**Why 0.94 is probably optimistic:**

- **The labels are not a random sample.** Street View covers only fields next to roads, so the
  labeled parcels lean toward roadside fields, and only parcels whose crop was clearly visible were
  labeled.
- **Some labels were corrected after a first score of 0.90.** Alfalfa was the weakest class (0.76).
  Its NDVI rule was tightened, 7 alfalfa labels that looked like annual crops were removed, and 6
  others were added. The score then rose to 0.94, and alfalfa to 0.91. The corrections were about the
  labels, but they were prompted by the score.
- **The setting was the best of four**, chosen on the same folds.
- **Neighboring fields can fall in different folds**, and they tend to look alike.

**Outside Majes the model is unsure, and says so.** The test squares have no known crop, so they
can't show accuracy, but they do show confidence. In the three Majes squares, 4 of 24 campaigns were
below 60 % confidence. In the nine coastal squares, 51 of 72 were. Two of them are tree orchards
(ICA-1, and PIU-3, where the main local crop is mango), which the model has no class for.

## The valley count

The latest count (December 12, with images up to December 9) covers 16,162 ha of farmland in the
Pampa de Majes. "Mapped" is the area of the pixels given each class, which the dashboard shows first.
"Corrected range" is the 95 % range after adjusting for the model's known mistakes (Olofsson et al.,
2014).

| Class | 2026/27 so far, mapped | Corrected range | 2025/26 at the same date, mapped |
|---|---:|---:|---:|
| Other annual crops | 10,619 ha | 8,834 to 10,246 ha | 9,736 ha |
| Alfalfa | 1,700 ha | 1,050 to 1,830 ha | 1,654 ha |
| Grape | 1,417 ha | 1,776 to 3,078 ha | 1,413 ha |
| Avocado | 1,259 ha | 1,137 to 1,849 ha | 1,438 ha |
| Planted, not yet identifiable | 831 ha | — | 1,197 ha |
| Fallow/bare | 335 ha | 212 to 650 ha | 724 ha |

How to read it:

- **For grape and other annual crops, the mapped figure lies outside its own range.** With images
  to December only, the model finds 15 of the 26 labeled vineyard campaigns and takes 7 for annual
  crops, so the correction moves area from annual crops to grape. The true grape area is probably
  higher than the mapped one.
- **The ranges assume the labels are a random sample, which they are not.** Treat them as a guide
  to the size of the error, not as a guarantee.
- **Early counts change as the season goes on.** Counted with images to December 10, 2025/26 had
  1,438 ha of avocado and 1,654 ha of alfalfa; counted whole, the same campaign has 1,123 and
  1,038 ha. That is why the dashboard compares each campaign with the previous one at the same date.
- **Small changes between campaigns shouldn't be read as real.** On December 7 alfalfa was 19 %
  above last year and grape 9 % above; five days later, with December's images, they were 3 % above
  and level.

### What the partner said

On December 12 the partner, who farms in the Pampa, estimated that it has **about 3,000 ha of
grape**. The figure is for the Pampa de Majes only, the same area Fundoscope counts, without Siguas
or the river valley. It is an estimate from experience, not a measurement. Fundoscope's counts are
all lower:

| Count | Grape, mapped | Grape, corrected (95 % range) |
|---|---:|---:|
| 2026/27 so far (to December 10) | 1,417 ha | 2,427 ha (1,776 to 3,078) |
| 2025/26, whole campaign | 1,375 ha | 1,830 ha (1,320 to 2,340) |
| 2024/25, whole campaign | 1,237 ha | 1,692 ha (1,190 to 2,194) |

- **If the partner is right, the map shows less than half of the grape.** 3,000 ha is inside the
  corrected range of the current count, close to its top, but above the ranges of both whole
  campaigns.
- **The missing vineyards are probably counted as "other annual crops".** That is the mistake the
  model makes in cross-validation, and the one it makes on the partner's own vineyard (ARE-0001).
- **The grape labels are few:** 16 parcels, 14 of them in Majes, all next to roads. They may
  not cover the different ages and trellises of the Pampa's vineyards.
- **Nothing was changed to match the partner's figure.** The next step would be to label more
  vineyards, retrain, and test on new field-verified parcels.

Asked about the other crops, the partner put **avocado at 500 to 1,000 ha** and said he wasn't
sure. He doesn't know the alfalfa area, so the alfalfa count has no outside check. Fundoscope's
avocado counts are all higher:

| Count | Avocado, mapped | Avocado, corrected (95 % range) |
|---|---:|---:|
| 2026/27 so far (to December 10) | 1,259 ha | 1,493 ha (1,137 to 1,849) |
| 2025/26, whole campaign | 1,123 ha | 1,373 ha (1,070 to 1,675) |
| 2024/25, whole campaign | 1,119 ha | 1,369 ha (1,067 to 1,671) |

- **If the partner is right, the map overcounts avocado.** Every count, and every corrected range,
  is above the top of the partner's estimate, though the ranges of the whole campaigns start only
  about 70 ha above it.
- **The labels don't explain it.** In cross-validation, every campaign the model called avocado
  was avocado (35 of 35). The model for the campaign in progress, which only sees the months up to
  December, was right on 35 of the 37 it called avocado. If the map overcounts, the extra fields
  are probably of a kind the labels don't contain. That was not checked.
- **The partner is less sure of this figure than of the grape one**, so it is weaker evidence.
  Nothing was changed to match it.

On December 16 the partner also looked at the valley map on the dashboard and said it looks good.

## What falls short

- **FR-04: one NDVI date is 0.003 over the limit.** On 2019-08-03 Fundoscope gives 0.744 and
  Copernicus Browser 0.711. The other two dates differ by 0.006 and 0.018. The cause is the pixel
  grid: Fundoscope's own request, repeated on the Browser's grid, returns the Browser's value. The
  formula is the same, but the requirement compares the two values as they are, so it is not met.
- **FR-03: one parcel cost more than the limit.** PIU-1 (Piura, 2.25 ha) used 41.5 processing units
  against a limit of 30. It had 1,246 satellite dates where the others had about 650, probably
  because two orbits overlap there. The other 12 parcels used 21.3 to 22.1.
- **FR-14: the weekly refreshes started late.** The specification asks for one a week from
  December 4. The first ran on December 7 and the second on December 12. The rest of FR-14 was
  met, so it is partly met.

## Differences from the specification

Small changes made during the project, and why:

| Area | Specification | What was delivered | Why |
|---|---|---|---|
| Labels (FR-06) | Every label has a Street View link or a field record | 22 of the 166, all the fallow/bare ones, come from satellite images, each with its month and a link to the place | Idle fields next to Street View roads are rare |
| Regions (FR-06) | At least 150 parcels (target 200) from at least three regions | 166 parcels: 162 in Majes, 2 in Ica, 2 in La Libertad, none in Piura | The wording is met, but the other regions are too few to matter |
| Classes (FR-06) | 11 starting classes; small ones merged | 5 classes. Asparagus, blueberry, citrus, mango, sugarcane, and rice had no labeled parcel | The labels are from the Pampa, where none was labeled |
| Final test (FR-06) | In Week 12 | November 28 (Week 9), with the model in use today (same file hash) | The model was already final |
| Confidence (FR-06) | A number from 0 to 1 | Shown as a percentage | Easier to read |
| Campaign in progress (Figure 6) | A partial crop | "Too early to tell" in the parcel report | The parcel model needs all 12 months |
| Valley map (Figure 5) | Every pixel colored by its crop, on one map | One crop at a time over the farmland | Five crop colors at once were hard to tell apart |
| Valley bars (Figure 5) | One bar per crop on a shared scale | Each crop has its own scale, and the corrected range is its own bar | Small crops were unreadable next to "other annual crops"; the range is not centered on the mapped hectares |
| Update date (FR-15) | "Actualizado" is the date of the newest image | "Actualizado" is the day of the refresh, and the newest image has its own line | Each date says one thing |
| Crop changes (FR-27) | "Perennial removed" and "established" | Also "perennial replaced", when one perennial follows another | A case the specification didn't name |

Three smaller points:

- The web report shows ARE-0001 at 50 and 51 % for the two campaigns the final test scored at 48 and
  49 %. The images were downloaded separately for each. The predicted crop is the same.
- Two trial counts of the valley from November 24, made before the dashboard existed, are not in the
  database.
- Corn is counted in "other annual crops". As its own class, the score would drop from 0.94 to 0.88
  ([experiment](eval/corn_experiment.md)).

## Known limits

- **An idle field can look active.** If the previous crop is still green in August, when the campaign
  starts, the active area is high and the abandonment flag is missed. This happened on ARE-0171 (93 %
  active while idle); its crop-change and unusual-campaign flags were raised.
- **"Low data" on the coast.** The coast is cloudy from June to November. By December 9 the coastal
  squares had 5 to 15 clear dates in the new campaign, against 34 or 35 in Majes, so 8 of the 9 are
  marked "low data".
- **Aquifer outlines are approximate.** The official map could not be reached, so they come from an
  older ANA map. The Lanchas outline is probably too large.
- **It is a screening tool.** It does not replace a legal or agronomic appraisal, and every report
  says so.

## Still open

| Check | Requirement | Result |
|---|---|---|
| Partner confirms the farmed and idle campaigns of the partner's parcels | FR-05 | *open* |
| The worked example in the area-estimate test, checked against the printed paper (Olofsson et al., 2014, section 5) | FR-14 | *open* |

## How to repeat it

From `backend/`, with the labels and the downloaded images (neither is in the repository):

```
uv run pytest
uv run fundoscope model train --report ../docs/eval/rf_cv.md
uv run fundoscope model final-test
uv run --group transformer fundoscope model compare --report ../docs/eval/model_comparison.md
uv run fundoscope valley refresh majes --dry-run
```

`model final-test` prints the saved result; it does not score the parcels again. The checks against
QGIS and Copernicus Browser are described step by step in [spec_checks.md](eval/spec_checks.md).
