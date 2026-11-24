import csv
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["colleges"])

DATA_PATH = Path(__file__).resolve().parents[4] / "data" / "colleges" / "colleges.csv"


class CollegeOut(BaseModel):
    s_no: int
    name: str
    highest_package: str
    average_package: str


@router.get("/colleges", response_model=list[CollegeOut])
def get_colleges():
    """Returns curated VTU engineering colleges and placement benchmarks."""
    if not DATA_PATH.exists():
        return []
    with open(DATA_PATH, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [
            CollegeOut(
                s_no=int(r["s_no"]),
                name=r["college_name"],
                highest_package=r["highest_package"],
                average_package=r["average_package"],
            )
            for r in reader
        ]
