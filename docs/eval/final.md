# Final test on the field-verified parcels

Scored on 2026-11-28 with the frozen model rf_v1 (trained 2026-11-23; the SHA-256 of `rf_v1.joblib` starts with `d70225339d98`). The partner's field-verified parcels never entered training, tuning, or the cross-validation (FR-06). Each campaign is predicted as the parcel report predicts it: every pixel at least 15 m inside the parcel, and the class with the highest mean probability.

**Accuracy: 2 of 4 parcel-campaigns (50%)**, on 3 parcels; 95 % interval 15% to 85% (Wilson). For comparison, the model's cross-validated macro-F1 on the labeled parcels is 0.94.

| Parcel | Campaign | Field record | Model class | Predicted | Confidence | Pixels | Result |
|---|---|---|---|---|---:|---:|---|
| ARE-0125 | 2024/25 | paprika | other annual crops | other annual crops | 80% | 79 | right |
| ARE-0126 | 2024/25 | paprika | other annual crops | other annual crops | 81% | 63 | right |
| ARE-0001 | 2023/24 | grape | grape | other annual crops | 48% | 131 | wrong |
| ARE-0001 | 2024/25 | grape | grape | other annual crops | 49% | 131 | wrong |

Macro-F1: 0.33, over the classes in the records or the predictions. F1 per class: grape 0.00, other annual crops 0.67.

Confusion matrix (rows: field record, columns: predicted class):

| | grape | other annual crops |
|---|---:|---:|
| **grape** | 0 | 2 |
| **other annual crops** | 0 | 2 |

Notes:

- 4 parcel-campaigns are few: each one moves the accuracy by 25%. Campaigns of the same parcel aren't independent, so the interval is, if anything, too narrow. The cross-validation on the labeled parcels remains the main measure of the model.
