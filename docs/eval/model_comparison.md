# Random Forest against a temporal Transformer (FR-16)

Run on 2026-12-06 with one command, from `backend/`:

```
uv run --group transformer fundoscope model compare --report ../docs/eval/model_comparison.md
```

Both models are scored on the same 8,715 training pixels of 166 labeled parcels (192 parcel-campaigns). They are exactly the training pixels of rf_v1, the crop model in use (the fingerprint matches its model card). The folds are the same as FR-06's: 5-fold cross-validation grouped by parcel (each fold is scored on parcels the model never saw), and each parcel-campaign gets the class with the highest mean probability over its pixels. Each model is trained 3 times, with seeds 0, 1, 2; the scores are the mean.

**Result: the Random Forest stays the crop model.** The Transformer's macro-F1 is 0.961 against the forest's 0.939: 0.022 higher; FR-16 asks for at least 0.03 higher to replace the forest.

| | Random Forest | Transformer |
|---|---:|---:|
| **Macro-F1** | **0.939** | **0.961** |
| Macro-F1 by seed | 0.941, 0.941, 0.935 | 0.964, 0.959, 0.960 |
| F1 alfalfa (18) | 0.906 | 0.991 |
| F1 avocado (38) | 0.964 | 0.954 |
| F1 fallow/bare (22) | 0.977 | 0.977 |
| F1 grape (26) | 0.890 | 0.922 |
| F1 other annual crops (88) | 0.958 | 0.959 |
| Training time, one fold | 1.7 s | 38.2 s |
| Prediction time, 1,000 pixels | 53.6 ms | 8.2 ms |
| Parameters | 138,968 tree nodes | 68,997 weights |

The number after each class is its parcel-campaigns. A fold trains on about four fifths of the pixels. Times are from this computer: CPU only, 24 logical cores, both models using all of them (scikit-learn 1.9.1, PyTorch 2.15.0+cpu with 16 threads).

## How sure the difference is

With seed 0 of each, the Transformer's macro-F1 minus the forest's is +0.023, with a 95 % interval of -0.005 to +0.054 (2,000 resamples of whole parcels, with all their campaigns). Of the 192 parcel-campaigns, 1 is right only with the forest and 4 only with the Transformer; the others are right or wrong with both.

## The two models

- **Random Forest:** the settings of rf_v1 (n_estimators 500, max_features sqrt, min_samples_leaf 5, class weights `balanced_subsample`), on the 150 features of each pixel: 12 monthly values for 12 months and 6 measures of the NDVI curve. Its size is the nodes of its trees, each a split (a feature and a threshold) or a leaf (the class shares).
- **Transformer:** each pixel is a sequence of 12 months, each with the same 12 monthly values the forest gets (the 10 bands, NDVI, and NDWI); the 6 curve measures are left out, since the Transformer reads the curve itself. A linear layer takes each month to 64 numbers, a learned vector per month marks its place in the campaign, 2 encoder layers (4 attention heads, feed-forward 128, dropout 0.1) let every month attend to the others, and the mean over the months goes through a linear layer to the classes. Trained for 40 epochs in batches of 128 with AdamW (weight decay 0.01) and a one-cycle learning rate up to 0.001, with class-weighted cross-entropy so every class counts the same, as with the forest. Inputs are standardized with each training fold's mean and standard deviation.

The Transformer's settings were fixed before the first run and not tuned. The forest's were chosen from 4 settings on these same folds (FR-06), which favors the forest slightly.

## Confusion matrices, seed 0

Rows: labeled class; columns: predicted class; parcel-campaigns.

Random Forest:

| | alfalfa | avocado | fallow/bare | grape | other annual crops |
|---|---:|---:|---:|---:|---:|
| **alfalfa** | 16 | 0 | 0 | 0 | 2 |
| **avocado** | 1 | 35 | 0 | 1 | 1 |
| **fallow/bare** | 0 | 0 | 21 | 0 | 1 |
| **grape** | 0 | 0 | 0 | 22 | 4 |
| **other annual crops** | 0 | 0 | 0 | 0 | 88 |

Transformer:

| | alfalfa | avocado | fallow/bare | grape | other annual crops |
|---|---:|---:|---:|---:|---:|
| **alfalfa** | 18 | 0 | 0 | 0 | 0 |
| **avocado** | 0 | 36 | 0 | 0 | 2 |
| **fallow/bare** | 0 | 0 | 21 | 1 | 0 |
| **grape** | 0 | 0 | 0 | 23 | 3 |
| **other annual crops** | 0 | 0 | 0 | 1 | 87 |
