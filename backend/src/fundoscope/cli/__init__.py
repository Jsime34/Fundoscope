"""Command-line interface: `uv run fundoscope <command>`.

Submodules: `checks` (setup checks), `history` (a parcel's history), `plots` (PNG charts),
`labels` (checks the labeled parcels and downloads their training pixels), `model` (trains
the crop model and scores it once on the field-verified parcels), `valley` (counts the crop
hectares of a valley), `db` (the PostGIS database).
"""

import argparse
from datetime import date
from pathlib import Path

from fundoscope.cli.checks import check_cdse, check_db
from fundoscope.cli.db import run_db_tables, run_db_upgrade
from fundoscope.cli.history import run_history
from fundoscope.cli.labels import run_labels_check, run_labels_extract
from fundoscope.cli.model import run_model_compare, run_model_final_test, run_model_train
from fundoscope.cli.valley import run_valley_refresh
from fundoscope.sentinel import ARCHIVE_START


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fundoscope",
        description="Satellite crop monitoring and parcel due diligence for coastal Peru.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-db", help="connect to PostGIS and print its version")
    sub.add_parser("check-cdse", help="test Copernicus Data Space credentials and API access")

    history = sub.add_parser(
        "history", help="campaign-by-campaign history of a parcel (KML, KMZ, or GeoJSON file)"
    )
    history.add_argument("file", type=Path, help="parcel boundary file")
    history.add_argument(
        "--start",
        type=date.fromisoformat,
        default=ARCHIVE_START,
        help=f"first day, YYYY-MM-DD (default {ARCHIVE_START})",
    )
    history.add_argument(
        "--end", type=date.fromisoformat, default=None, help="last day (default today)"
    )
    history.add_argument(
        "--active-area",
        action="store_true",
        help="also download monthly composites: %% active area and, with a trained model, the "
        "crop of each campaign (about 7 openEO credits per campaign)",
    )
    history.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output folder (default data/private/history/<parcel name>)",
    )

    labels = sub.add_parser("labels", help="work with the labeled training parcels")
    labels_sub = labels.add_subparsers(dest="labels_command", required=True)
    labels_check = labels_sub.add_parser(
        "check", help="check the labels against FR-06 and count the parcels per crop class"
    )
    labels_check.add_argument(
        "file", type=Path, nargs="?", default=None, help="default data/labels/labels.gpkg"
    )
    labels_extract = labels_sub.add_parser(
        "extract",
        help="download the training pixels of every label (uses openEO credits), then "
        "check each label against its NDVI curve",
    )
    labels_extract.add_argument(
        "file", type=Path, nargs="?", default=None, help="default data/labels/labels.gpkg"
    )
    labels_extract.add_argument(
        "--used-credits",
        type=float,
        default=None,
        help="openEO credits already used this month (Billing tab of the openEO Algorithm "
        "Plaza); "
        "the run stops before 80 %% of the month's quota",
    )
    labels_extract.add_argument(
        "--cap", type=float, default=None, help="spend at most this many credits in this run"
    )
    labels_extract.add_argument(
        "--dry-run", action="store_true", help="only count what is left to download"
    )

    model = sub.add_parser("model", help="the crop model")
    model_sub = model.add_subparsers(dest="model_command", required=True)
    model_train = model_sub.add_parser(
        "train",
        help="cross-validate and train the crop model and its season-to-date models on the "
        "labeled parcels",
    )
    model_train.add_argument(
        "file", type=Path, nargs="?", default=None, help="default data/labels/labels.gpkg"
    )
    model_train.add_argument(
        "--out", type=Path, default=None, help="folder for the model files (default models/)"
    )
    model_train.add_argument(
        "--report", type=Path, default=None, help="also save the report here (docs/eval/rf_cv.md)"
    )
    final_test = model_sub.add_parser(
        "final-test",
        help="score the frozen model once on the field-verified parcels (uses openEO credits "
        "the first time)",
    )
    final_test.add_argument(
        "file", type=Path, nargs="?", default=None, help="default data/labels/labels.gpkg"
    )
    final_test.add_argument(
        "--models", type=Path, default=None, help="folder of the model files (default models/)"
    )
    final_test.add_argument(
        "--report", type=Path, default=None, help="also save the report here (docs/eval/final.md)"
    )
    final_test.add_argument(
        "--used-credits",
        type=float,
        default=None,
        help="openEO credits already used this month (Billing tab of the openEO Algorithm "
        "Plaza); the run stops before 80 %% of the month's quota",
    )
    final_test.add_argument(
        "--cap", type=float, default=None, help="spend at most this many credits in this run"
    )
    final_test.add_argument(
        "--dry-run", action="store_true", help="only count what is left to download"
    )
    final_test.add_argument(
        "--again",
        action="store_true",
        help="score again even though a result is saved (every scoring is listed in the report)",
    )
    compare = model_sub.add_parser(
        "compare",
        help="cross-validate the Random Forest against a temporal Transformer on the same "
        "folds (FR-16; needs `uv run --group transformer`)",
    )
    compare.add_argument(
        "file", type=Path, nargs="?", default=None, help="default data/labels/labels.gpkg"
    )
    compare.add_argument(
        "--models", type=Path, default=None, help="folder of the model files (default models/)"
    )
    compare.add_argument(
        "--report",
        type=Path,
        default=None,
        help="also save the comparison here (docs/eval/model_comparison.md)",
    )
    compare.add_argument(
        "--seeds", type=int, default=None, help="times each model is trained (default 3)"
    )

    valley = sub.add_parser("valley", help="the valley crop monitor")
    valley_sub = valley.add_subparsers(dest="valley_command", required=True)
    valley_refresh = valley_sub.add_parser(
        "refresh",
        help="download the newest images and count the crop hectares of a valley (uses openEO "
        "credits)",
    )
    valley_refresh.add_argument("slug", help="the valley's folder in data/valley, e.g. majes")
    valley_refresh.add_argument(
        "--used-credits",
        type=float,
        default=None,
        help="openEO credits already used this month (Billing tab of the openEO Algorithm "
        "Plaza); the run stops before 80 %% of the month's quota",
    )
    valley_refresh.add_argument(
        "--cap", type=float, default=None, help="spend at most this many credits in this run"
    )
    valley_refresh.add_argument(
        "--dry-run", action="store_true", help="only show what would be downloaded and counted"
    )

    db = sub.add_parser("db", help="the PostGIS database")
    db_sub = db.add_subparsers(dest="db_command", required=True)
    db_sub.add_parser("upgrade", help="create or update the tables")
    db_sub.add_parser("tables", help="list the tables with their rows and spatial indexes")

    args = parser.parse_args(argv)
    if args.command == "check-db":
        return check_db()
    if args.command == "check-cdse":
        return check_cdse()
    if args.command == "db":
        return run_db_upgrade() if args.db_command == "upgrade" else run_db_tables()
    if args.command == "labels" and args.labels_command == "extract":
        return run_labels_extract(args.file, args.used_credits, args.cap, dry_run=args.dry_run)
    if args.command == "labels":
        return run_labels_check(args.file)
    if args.command == "valley":
        return run_valley_refresh(args.slug, args.used_credits, args.cap, dry_run=args.dry_run)
    if args.command == "model" and args.model_command == "final-test":
        return run_model_final_test(
            args.file,
            args.models,
            args.report,
            used_credits=args.used_credits,
            cap=args.cap,
            dry_run=args.dry_run,
            again=args.again,
        )
    if args.command == "model" and args.model_command == "compare":
        return run_model_compare(args.file, args.models, args.report, seeds=args.seeds)
    if args.command == "model":
        return run_model_train(args.file, args.out, args.report)
    if args.command == "history":
        return run_history(args.file, args.start, args.end, args.out, active_area=args.active_area)
    return 1
