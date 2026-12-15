from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ImportIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    sheet: str | None = Field(default=None, max_length=120)
    allow_duplicate: bool = False


class DatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class ColumnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    position: int
    dtype: str
    semantic_type: str
    business_role: str | None
    null_count: int
    unique_count: int
    is_identifier: bool
    stats: dict | None = None


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version: int
    parent_version_id: str | None
    row_count: int
    column_count: int
    note: str | None
    created_at: datetime


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    name: str
    table_name: str
    description: str | None
    original_filename: str
    file_type: str
    sheet_name: str | None
    file_size: int
    status: str
    error: str | None
    current_version_id: str | None
    metric_config: dict | None
    created_at: datetime
    updated_at: datetime
    row_count: int | None = None
    column_count: int | None = None
    quality_score: float | None = None
    version: int | None = None
    kind: str | None = None


class DatasetDetail(DatasetOut):
    columns: list[ColumnOut] = []


class MetricConfigIn(BaseModel):
    """Manual business-role mapping, e.g. {"revenue": "Sales", "cost": "Cost", "date": "Order_Date"}."""
    roles: dict[str, str | None]


class PreviewOut(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    total: int
    offset: int
    limit: int
    version_id: str
