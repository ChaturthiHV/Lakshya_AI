"""Load the reviewed CSV files from data/ into the database, in dependency order.

    cd backend
    python -m scripts.import_csv --dry-run        # validate everything, write nothing
    python -m scripts.import_csv                  # import (all or nothing per file)
    python -m scripts.import_csv --only skills courses

Files that do not exist yet, or that contain only a header row, are skipped with a note.
Exit code 1 if any file has rejected rows.
"""
import argparse
import sys

from app.core.config import settings
from app.core.csv_common import ImportRejected, parse_csv, run_import
from app.core.db import SessionLocal
from app.core.model_loader import load_models
from app.services.student import csv_importer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", nargs="*", help="dataset names to load")
    args = parser.parse_args()

    load_models()
    specs = csv_importer.all_datasets()
    names = [n for n in csv_importer.IMPORT_ORDER if n in specs]
    if args.only:
        unknown = set(args.only) - set(specs)
        if unknown:
            print("Unknown dataset(s): " + ", ".join(sorted(unknown)), file=sys.stderr)
            return 2
        names = [n for n in names if n in args.only]

    failed = False
    if args.dry_run:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.core.db import Base

        dry_engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(dry_engine)
        session_factory = sessionmaker(bind=dry_engine)
    else:
        session_factory = SessionLocal

    with session_factory() as db:
        for name in names:
            spec = specs[name]
            path = settings.data_dir / spec.default_file
            if not path.exists():
                print(f"- {name}: {spec.default_file} not found, skipped")
                continue
            content = path.read_bytes()
            _, rows = parse_csv(content)
            if not rows:
                print(f"- {name}: no data rows yet, skipped")
                continue
            try:
                report = run_import(spec, db, content, commit=True)
            except ImportRejected as e:
                report = e.report
            if report.rows_rejected:
                failed = True
                print(f"x {name}: {report.rows_rejected} of {report.rows_total} rows rejected")
                for err in report.errors[:10]:
                    print(f"    row {err.row}, {err.field}: {err.message}")
            else:
                verb = "valid" if args.dry_run else "written"
                print(f"+ {name}: {report.rows_valid if args.dry_run else report.rows_written} rows {verb}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
