"""Orchestration.

Combines the pure domain modules with the adapters (db, sentinel): e.g. "analyze a parcel" =
check the DB cache, fetch missing Sentinel-2 dates, compute campaigns, classify, flag, store.
Used by both the CLI and the API worker so the logic lives in one place. Weeks 3-10.

Submodules: `parcel_history` (file or stored data -> campaign table), `parcel_store` (store,
update, and reopen parcels, FR-02), `jobs` (analyses as background jobs, FR-13),
`training_data` (labels -> training pixels, within the quota), `train_model` (training
pixels -> saved crop model and season-to-date models, model card, and cross-validation
report), `final_test` (the frozen model scored once on the field-verified parcels),
`compare_models` (the forest against a temporal Transformer, FR-16; needs PyTorch, so it isn't
imported here),
`valley_refresh` (the valley's new composites -> hectares per crop class, FR-14),
`valley_store` (a counted valley's files, and `CountedValleys`: the files with the counts
in PostGIS), `neighbors` (a parcel against the farmland around it, from a counted valley's
saved data, FR-08).
"""

from fundoscope.pipeline.final_test import (
    FIELD_DIR,
    RECORD_FILE,
    FinalTestPlan,
    download_field_pixels,
    format_final_report,
    load_final_test,
    model_fingerprint,
    plan_final_test,
    score_final_test,
    wilson_interval,
)
from fundoscope.pipeline.parcel_history import ParcelHistory, parcel_history
from fundoscope.pipeline.train_model import (
    CARD_FILE,
    MODEL_FILE,
    REPORT_FILE,
    SEASON_DIR,
    SEASON_MONTHS,
    TrainedModel,
    format_cv_report,
    load_crop_model,
    load_model_card,
    season_model_file,
    train_crop_model,
)
from fundoscope.pipeline.training_data import (
    DONE,
    FAILED,
    LOG_FILE,
    NO_CLEAR_PIXELS,
    TOO_NARROW,
    Extraction,
    Task,
    TaskResult,
    extract_training_data,
    extraction_tasks,
    load_training_pixels,
    pending,
)
from fundoscope.pipeline.valley_refresh import Plan, Refresh, plan_refresh, refresh_valley
from fundoscope.pipeline.valley_store import (
    CountedValleys,
    ValleyError,
    load_valley,
    valley_dir,
)

__all__ = [
    "CARD_FILE",
    "DONE",
    "FAILED",
    "FIELD_DIR",
    "LOG_FILE",
    "MODEL_FILE",
    "NO_CLEAR_PIXELS",
    "RECORD_FILE",
    "REPORT_FILE",
    "SEASON_DIR",
    "SEASON_MONTHS",
    "TOO_NARROW",
    "CountedValleys",
    "Extraction",
    "FinalTestPlan",
    "ParcelHistory",
    "Plan",
    "Refresh",
    "Task",
    "TaskResult",
    "TrainedModel",
    "ValleyError",
    "download_field_pixels",
    "extract_training_data",
    "extraction_tasks",
    "format_cv_report",
    "format_final_report",
    "load_crop_model",
    "load_model_card",
    "load_final_test",
    "load_training_pixels",
    "load_valley",
    "model_fingerprint",
    "parcel_history",
    "pending",
    "plan_final_test",
    "plan_refresh",
    "refresh_valley",
    "score_final_test",
    "season_model_file",
    "train_crop_model",
    "valley_dir",
    "wilson_interval",
]
