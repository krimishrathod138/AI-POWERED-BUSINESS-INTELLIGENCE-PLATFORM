from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

CHART_TYPES = "^(line|bar|hbar|pie|donut|area|scatter|heatmap|table|kpi)$"


class Measure(BaseModel):
    column: str = "*"
    agg: str = Field(default="sum", pattern="^(sum|avg|median|min|max|count|count_distinct|std|var)$")
    alias: str | None = Field(default=None, max_length=80)


class Filter(BaseModel):
    column: str
    op: str = Field(default="eq", pattern="^(eq|neq|gt|gte|lt|lte|in|not_in|contains|is_null|not_null|between)$")
    value: Any = None


class DateDimension(BaseModel):
    column: str
    grain: str = Field(default="month", pattern="^(day|week|month|quarter|year)$")


class DateRange(BaseModel):
    column: str | None = None
    start: str | None = None
    end: str | None = None


class Sort(BaseModel):
    by: str | None = None
    desc: bool = True


class QuerySpec(BaseModel):
    dimensions: list[str] = Field(default_factory=list, max_length=3)
    date_dimension: DateDimension | None = None
    measures: list[Measure] = Field(default_factory=list, max_length=6)
    filters: list[Filter] = Field(default_factory=list, max_length=20)
    date_range: DateRange | None = None
    sort: Sort | None = None
    limit: int = Field(default=500, ge=1, le=5000)


class QueryIn(QuerySpec):
    dataset_id: str


class WidgetIn(BaseModel):
    id: str | None = None
    dataset_id: str
    title: str = Field(min_length=1, max_length=160)
    chart_type: str = Field(pattern=CHART_TYPES)
    config: QuerySpec
    width: int = Field(default=6, ge=3, le=12)
    drill_hierarchy: list[str] = Field(default_factory=list, max_length=4)


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    filters: dict | None = None
    widgets: list[WidgetIn] = Field(default_factory=list, max_length=40)


class WidgetOut(BaseModel):
    id: str
    dataset_id: str
    title: str
    chart_type: str
    config: dict
    position: int
    width: int


class DashboardOut(BaseModel):
    id: str
    workspace_id: str
    name: str
    description: str | None
    filters: dict | None
    created_at: datetime
    updated_at: datetime
    widget_count: int = 0
    widgets: list[WidgetOut] = []


class DashboardDataIn(BaseModel):
    filters: list[Filter] = Field(default_factory=list)
    date_range: DateRange | None = None
