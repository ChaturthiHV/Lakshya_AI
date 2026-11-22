"""Shared CSV import machinery used by every module's csv_loader.py and by the admin importer.

Every curated row must carry source_url, source_name and date_checked (plan: "no made-up numbers").
A module describes each dataset with a DatasetSpec; this file does the parsing, the shared checks and the
dry-run / commit flow.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from typing import Callable
from urllib.parse import urlparse

from sqlalchemy.orm import Session

SOURCE_COLUMNS = ("source_url", "source_name", "date_checked")
MAX_ROWS = 20000


@dataclass
class RowError:
    row: int  # 1-based data row (the header is row 0)
    field: str
    message: str

    def as_dict(self) -> dict:
        return {"row": self.row, "field": self.field, "message": self.message}


@dataclass
class ImportReport:
    rows_total: int = 0
    rows_valid: int = 0
    rows_rejected: int = 0
    errors: list[RowError] = field(default_factory=list)
    rows_written: int = 0

    def dry_run_dict(self) -> dict:
        return {
            "rows_total": self.rows_total,
            "rows_valid": self.rows_valid,
            "rows_rejected": self.rows_rejected,
            "errors": [e.as_dict() for e in self.errors[:200]],
        }


class ImportRejected(Exception):
    def __init__(self, report: ImportReport):
        self.report = report


# validate(row, db) -> list of (field, message); db lets a spec check foreign keys.
Validator = Callable[[dict, Session], list[tuple[str, str]]]
Upserter = Callable[[Session, list[dict]], int]


@dataclass
class DatasetSpec:
    name: str
    required_columns: list[str]
    validate: Validator
    upsert: Upserter
    default_file: str = ""  # path under data/, used by scripts/import_csv.py
    # Optional whole-file check run on the rows that passed row checks, e.g. "no cycle in the graph".
    # Returns (row_number_in_good_list, field, message); row numbers are 1-based positions in that list.
    validate_file: Callable[[list[dict], Session], list[tuple[int, str, str]]] | None = None
    needs_source: bool = True  # link_check_log style audit rows do not need a source of their own

    @property
    def all_required(self) -> list[str]:
        cols = list(self.required_columns)
        if self.needs_source:
            cols += [c for c in SOURCE_COLUMNS if c not in cols]
        return cols


def parse_csv(content: bytes) -> tuple[list[str], list[dict]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("The file is not UTF-8 text. Save the CSV as UTF-8 and try again.") from e
    reader = csv.DictReader(io.StringIO(text))
    columns = [c.strip() for c in (reader.fieldnames or [])]
    rows: list[dict] = []
    for raw in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items() if k is not None}
        if not any(row.values()):
            continue  # skip blank lines
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
    return columns, rows


GAP_FILL_PREFIX = "gap-fill"


def is_labelled_gap_fill(row: dict) -> bool:
    """A row the author has openly marked as not web-verified: no source_url, and a source_name that
    starts with "Gap-fill". It is accepted so it can be loaded, and the label stays in the database so
    it can be reviewed later. Anything else without a link is still rejected."""
    return not row.get("source_url", "") and row.get("source_name", "").strip().lower().startswith(GAP_FILL_PREFIX)


def check_source_fields(row: dict) -> list[tuple[str, str]]:
    errs: list[tuple[str, str]] = []
    url = row.get("source_url", "")
    parsed = urlparse(url)
    if not url:
        if not is_labelled_gap_fill(row):
            errs.append(("source_url", "source_url is required (or start source_name with \"Gap-fill\" to label an unverified row)."))
    elif parsed.scheme not in ("http", "https") or not parsed.netloc:
        errs.append(("source_url", "source_url must be a full http(s) link."))
    if not row.get("source_name"):
        errs.append(("source_name", "source_name is required."))
    d = row.get("date_checked", "")
    if not d:
        errs.append(("date_checked", "date_checked is required (YYYY-MM-DD)."))
    else:
        try:
            if date.fromisoformat(d) > date.today():
                errs.append(("date_checked", "date_checked cannot be in the future."))
        except ValueError:
            errs.append(("date_checked", "date_checked must look like 2026-11-15."))
    return errs


def check_url(row: dict, column: str, required: bool = True) -> list[tuple[str, str]]:
    value = row.get(column, "")
    if not value:
        return [(column, f"{column} is required.")] if required else []
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return [(column, f"{column} must be a full http(s) link.")]
    return []


def check_int(row: dict, column: str, lo: int | None = None, hi: int | None = None, required: bool = True):
    value = row.get(column, "")
    if value == "":
        return [(column, f"{column} is required.")] if required else []
    try:
        n = int(value)
    except ValueError:
        return [(column, f"{column} must be a whole number.")]
    if lo is not None and n < lo:
        return [(column, f"{column} must be at least {lo}.")]
    if hi is not None and n > hi:
        return [(column, f"{column} must be at most {hi}.")]
    return []


def check_choice(row: dict, column: str, choices: tuple[str, ...], required: bool = True):
    value = row.get(column, "")
    if value == "":
        return [(column, f"{column} is required.")] if required else []
    if value not in choices:
        return [(column, f"{column} must be one of: {', '.join(choices)}.")]
    return []


def check_required(row: dict, *columns: str) -> list[tuple[str, str]]:
    return [(c, f"{c} is required.") for c in columns if not row.get(c)]


def run_import(spec: DatasetSpec, db: Session, content: bytes, commit: bool) -> ImportReport:
    """Validate every row. With commit=True, write them only when none was rejected (all or nothing)."""
    columns, rows = parse_csv(content)
    report = ImportReport(rows_total=len(rows))
    missing = [c for c in spec.all_required if c not in columns]
    if missing:
        report.rows_rejected = len(rows)
        report.errors.append(RowError(0, ", ".join(missing), f"Missing column(s): {', '.join(missing)}."))
        if commit:
            raise ImportRejected(report)
        return report

    good: list[dict] = []
    for i, row in enumerate(rows, start=1):
        errs = list(spec.validate(row, db))
        if spec.needs_source:
            errs += check_source_fields(row)
        if errs:
            report.rows_rejected += 1
            report.errors += [RowError(i, f, m) for f, m in errs]
        else:
            good.append(row)
    if spec.validate_file and good:
        # map positions in `good` back to file row numbers
        file_rows = [i for i, row in enumerate(rows, start=1) if any(row is g for g in good)]
        for pos, f, m in spec.validate_file(good, db):
            report.errors.append(RowError(file_rows[pos - 1] if 0 < pos <= len(file_rows) else 0, f, m))
            report.rows_rejected += 1
        if report.rows_rejected and any(e for e in report.errors):
            good = [g for k, g in enumerate(good, start=1) if not any(e.row == file_rows[k - 1] for e in report.errors)]
    report.rows_valid = len(good)
    if not commit:
        return report
    if report.rows_rejected:
        raise ImportRejected(report)
    report.rows_written = spec.upsert(db, good)
    db.commit()
    return report
