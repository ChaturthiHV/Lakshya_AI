from pydantic import BaseModel


class DatasetOut(BaseModel):
    name: str
    required_columns: list[str]


class ImportErrorOut(BaseModel):
    row: int
    field: str
    message: str


class DryRunOut(BaseModel):
    rows_total: int
    rows_valid: int
    rows_rejected: int
    errors: list[ImportErrorOut]


class CommitOut(BaseModel):
    rows_written: int
