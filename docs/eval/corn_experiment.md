# Experiment: corn as its own class

Corn is the most common crop in the training labels: 35 of the 166 labeled parcels, and 35 of
the 88 parcels of "other annual crops". The class list of FR-06 has no corn, so the labels file
maps corn to "other annual crops", together with onion, artichoke, quinoa, paprika, garlic, and
tomato. This experiment measures how well the model would tell corn apart if corn were a class
of its own.

It is cross-validation only. No model was trained or saved: the model in use is still rf_v1,
with five classes (see `rf_cv.md`), and the final test in `final.md` was scored with it.

## How it was run

Run on 2026-11-29 with scikit-learn 1.9.1, on exactly the data of rf_v1: 8,715 training pixels,
192 parcel-campaigns, 166 parcels (the model card's data hash starts with `36529689196f`). The
field-verified parcels were not used.

Everything is the same as in `fundoscope model train`: the 500-tree Random Forest with balanced
class weights and seed 0, five folds grouped by parcel, the four settings of the grid, and the
same unit (a parcel-campaign, predicted as the class with the highest mean probability of its
pixels). The only change: the 35 corn parcels learn the class "corn" instead of "other annual
crops".

As a check, the same code first reproduced rf_v1's cross-validated macro-F1 (0.9409) exactly.
One difference remains: the folds keep about the same share of every class, so with a sixth
class some parcels fall in a different fold. That adds a little noise to the comparison.

## Results: full campaign (August to July)

The best of the four settings, as training would choose it, was `max_features` 0.3 and
`min_samples_leaf` 1.

| | rf_v1 (corn in "other annual crops") | Corn as its own class |
|---|---:|---:|
| Macro-F1 | 0.94 | **0.88** |
| Accuracy | 94.8 % (182 of 192) | **85.9 %** (165 of 192) |
| Macro recall | 92.2 % | **86.2 %** |

Both are above the FR-06 minimum (0.65) and target (0.75).

| Class | Campaigns | Recall | Precision | F1 |
|---|---:|---:|---:|---:|
| Alfalfa | 18 | 88.9 % | 94.1 % | 0.91 |
| Avocado | 38 | 92.1 % | 100 % | 0.96 |
| **Corn** | 35 | **65.7 %** (95 %: 49 % to 79 %) | 79.3 % | **0.72** |
| Fallow/bare | 22 | 95.5 % | 100 % | 0.98 |
| Grape | 26 | 84.6 % | 95.7 % | 0.90 |
| Other annual crops, without corn | 53 | 90.6 % | 71.6 % | 0.80 |

Confusion matrix (rows: labeled class, columns: predicted class):

| | alfalfa | avocado | corn | fallow/bare | grape | other annual crops |
|---|---:|---:|---:|---:|---:|---:|
| **alfalfa** | 16 | 0 | 0 | 0 | 0 | 2 |
| **avocado** | 1 | 35 | 0 | 0 | 1 | 1 |
| **corn** | 0 | 0 | 23 | 0 | 0 | 12 |
| **fallow/bare** | 0 | 0 | 0 | 21 | 0 | 1 |
| **grape** | 0 | 0 | 1 | 0 | 22 | 3 |
| **other annual crops** | 0 | 0 | 5 | 0 | 0 | 48 |

Macro-F1 of each setting:

| `max_features` | `min_samples_leaf` | Macro-F1 |
|---|---:|---:|
| sqrt | 1 | 0.8606 |
| sqrt | 5 | 0.8666 |
| 0.3 | 1 | **0.8778** |
| 0.3 | 5 | 0.8743 |

What the numbers say:

- The whole drop comes from corn and the other annual crops being mistaken for each other: 12
  corn campaigns were predicted as "other annual crops" and 5 the other way. These 17 swaps are
  exactly the 17 campaigns that are no longer right. Alfalfa, avocado, fallow/bare, and grape
  keep the recall they have in rf_v1.
- 8 of the 12 missed corn campaigns had a confidence below 60 %, so the parcel report would show
  them as uncertain rather than confidently wrong.
- With 35 corn campaigns, the corn recall is rough: its 95 % interval (Wilson) runs from 49 % to
  79 %.

## Results: season to date (August to November)

The valley count classifies the current campaign with a model trained on the months so far. On
December 4 that is August to November. The same experiment with those four months only (and the
setting chosen above):

| | rf_v1, August to November | Corn as its own class, August to November |
|---|---:|---:|
| Macro-F1 | 0.85 | **0.83** |
| Accuracy | 88.0 % (169 of 192) | **82.8 %** (159 of 192) |
| Corn recall | (no corn class) | **82.9 %** (29 of 35; 95 %: 67 % to 92 %) |
| Grape recall | 50.0 % (13 of 26) | 46.2 % (12 of 26) |

Corn is found more often with four months than with the whole campaign. A possible reason, not
checked: an annual parcel can grow corn and then another crop within one August-July campaign,
so the features of the whole year mix the two crops, while the first months show mostly the
corn.

## What adopting it would take

- **A change to the class list of FR-06**, to be disclosed as a deviation from the submitted
  specification.
- **A new model (rf_v2) after the final test.** The final test result (2 of 4) belongs to rf_v1.
  Scoring rf_v2 on the same field-verified parcels would not be a clean test, because their
  result is already known; a clean one needs new field-verified parcels.
- **New season-to-date models** before the next valley refresh, and lower headline numbers
  everywhere (macro-F1 0.94 to 0.88).
- No openEO credits: the corn pixels are already downloaded.

## How to repeat it

In a Python session in `backend/`, build the training table as `train_crop_model` does, give
the corn parcels their own class, and cross-validate each setting:

```python
import geopandas as gpd
from pathlib import Path
from fundoscope.ml import FOREST, GRID, cross_validate, training_table
from fundoscope.pipeline.training_data import extraction_tasks, load_training_pixels

labels = gpd.read_file("../data/labels/labels.gpkg")
pixels = load_training_pixels(extraction_tasks(labels), Path("../data/features"))
table = training_table(pixels, labels)  # add months=4 for August to November
corn = table["parcel_id"].map(labels.set_index("parcel_id")["crop"]).eq("corn")
table.loc[corn, ["crop_class", "target"]] = "corn"
for setting in GRID:
    print(setting, round(cross_validate(table, FOREST | setting).scores.macro_f1, 4))
```

Each setting takes about 20 to 60 seconds. Nothing is written to `models/`.
