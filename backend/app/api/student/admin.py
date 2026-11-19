from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.csv_common import ImportRejected
from app.core.db import get_db
from app.core.deps import require_admin
from app.models.student.user import User
from app.schemas.student.admin import CommitOut, DatasetOut, DryRunOut
from app.services.student import csv_importer

router = APIRouter(prefix="/admin/import", tags=["admin"])
MAX_BYTES = 5 * 1024 * 1024


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 5 MB.")
    return data


def _check_dataset(name: str) -> None:
    if csv_importer.get_spec(name) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown dataset '{name}'.")


@router.get("/datasets", response_model=list[DatasetOut])
def datasets(_: User = Depends(require_admin)):
    return csv_importer.list_datasets()


@router.post("/dry-run", response_model=DryRunOut)
async def dry_run(dataset: str = Query(...), file: UploadFile = File(...), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    _check_dataset(dataset)
    try:
        return csv_importer.dry_run(db, dataset, await _read(file)).dry_run_dict()
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.post("", response_model=CommitOut)
async def commit(dataset: str = Query(...), file: UploadFile = File(...), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    _check_dataset(dataset)
    try:
        report = csv_importer.commit(db, dataset, await _read(file))
    except ImportRejected as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Nothing was imported: {e.report.rows_rejected} row(s) have errors. Run a dry run to see them.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return {"rows_written": report.rows_written}
