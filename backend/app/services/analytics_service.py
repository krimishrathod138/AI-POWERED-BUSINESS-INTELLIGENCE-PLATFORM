"""Workspace-level analytics orchestration (dataset selection + KPI computation with caching)."""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from datetime import date, datetime

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import kpis
from app.analytics.engine import QueryError, aggregate
from app.analytics.roles import dataset_kind
from app.core import redis_backend
from app.models import Dataset, DatasetVersion
from app.services import dataset_service

_cache: OrderedDict[str, dict] = OrderedDict()
_lock = threading.Lock()
REDIS_TTL_SECONDS = 6 * 3600  # keys include the dataset version, so entries never go stale – the TTL only frees memory


def _jsonable(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, (datetime, date, pd.Timestamp)):
        return o.isoformat()
    raise TypeError(f"not JSON serialisable: {type(o).__name__}")


def _cached(key: str, fn):
    """LRU cache in-process; shared through Redis (as JSON, never pickle) when REDIS_URL is set."""
    r = redis_backend.client()
    if r is not None:
        rkey = "iq:kpi:" + hashlib.sha256(key.encode()).hexdigest()
        try:
            hit = r.get(rkey)
            if hit is not None:
                return json.loads(hit)
            val = fn()
            # Round-trip so the first caller gets exactly what later (cached) callers will get.
            raw = json.dumps(val, default=_jsonable, allow_nan=True)
            r.set(rkey, raw, ex=REDIS_TTL_SECONDS)
            return json.loads(raw)
        except (TypeError, ValueError):
            raise
        except Exception as e:  # noqa: BLE001 – Redis down: fall through to the in-process cache
            redis_backend.warn_unavailable(e)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    val = fn()
    with _lock:
        _cache[key] = val
        if len(_cache) > 64:
            _cache.popitem(last=False)
    return val


def _key(kind: str, ds: Dataset) -> str:
    return f"{kind}:{ds.current_version_id}:{json.dumps(ds.metric_config, sort_keys=True)}"


def dataset_kpis(db: Session, workspace_id: str, dataset_id: str) -> dict:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    roles = kpis.roles_of(ds.metric_config)
    kind = dataset_kind(roles)

    def compute():
        out = {"dataset": {"id": ds.id, "name": ds.name, "version": v.version, "rows": v.row_count}, "kind": kind}
        if kind in ("sales", "generic") and (roles.get("revenue") or roles.get("profit")):
            out["sales"] = kpis.sales_kpis(df, roles)
        if kind == "expenses":
            out["expenses"] = kpis.expense_kpis(df, roles)
        out["customers"] = kpis.customer_kpis(df, roles) if roles.get("customer") else {"available": False}
        return out

    return _cached(_key("kpis", ds), compute)


def ready_datasets(db: Session, workspace_id: str) -> list[Dataset]:
    return list(db.scalars(select(Dataset).where(Dataset.workspace_id == workspace_id, Dataset.status == "ready")
                           .order_by(Dataset.created_at)))


def pick(db: Session, workspace_id: str, kind: str, dataset_ids: list[str] | None = None) -> Dataset | None:
    """Pick the best dataset of a kind (largest current version)."""
    best, best_rows = None, -1
    for ds in ready_datasets(db, workspace_id):
        if dataset_ids and ds.id not in dataset_ids:
            continue
        if dataset_kind(kpis.roles_of(ds.metric_config)) != kind:
            continue
        v = db.get(DatasetVersion, ds.current_version_id)
        if v and v.row_count > best_rows:
            best, best_rows = ds, v.row_count
    return best


def overview(db: Session, workspace_id: str, dataset_ids: list[str] | None = None) -> dict:
    sales_ds = pick(db, workspace_id, "sales", dataset_ids)
    exp_ds = pick(db, workspace_id, "expenses", dataset_ids)
    out: dict = {"sales_dataset": None, "expense_dataset": None, "datasets": len(ready_datasets(db, workspace_id))}
    sales = None
    if sales_ds:
        k = dataset_kpis(db, workspace_id, sales_ds.id)
        sales = k.get("sales")
        totals = (sales or {}).get("totals") or {}
        if sales and (totals.get("records", 0) < 2 or not totals.get("revenue")):
            # A tiny or revenue-less file (e.g. a one-row tax summary detected as "sales") would put
            # "Revenue 0" on the dashboard and in reports. Skip it and say why instead of showing a fake KPI.
            out["skipped_datasets"] = [{"name": k["dataset"]["name"], "version": k["dataset"]["version"],
                                        "reason": f"only {totals.get('records', 0)} row(s)" if totals.get("records", 0) < 2 else "no revenue values"}]
            sales, sales_ds = None, None
        else:
            out["sales_dataset"] = k["dataset"]
            out["sales"] = sales
            out["customers"] = k.get("customers")
    if exp_ds:
        k = dataset_kpis(db, workspace_id, exp_ds.id)
        out["expense_dataset"] = k["dataset"]
        out["expenses"] = k.get("expenses")
    if sales and exp_ds:
        key = f"net:{_key('s', sales_ds)}:{_key('e', exp_ds)}"

        def compute():
            _, _, sdf = dataset_service.ready_dataset(db, workspace_id, sales_ds.id)
            _, _, edf = dataset_service.ready_dataset(db, workspace_id, exp_ds.id)
            return kpis.net_profit(sales, sdf, kpis.roles_of(sales_ds.metric_config), edf, kpis.roles_of(exp_ds.metric_config))

        out["net_profit"] = _cached(key, compute)
    else:
        out["net_profit"] = {"available": False, "reason": "Upload both a sales dataset and an expense dataset to compute net profit."}
    return out


def query(db: Session, workspace_id: str, dataset_id: str, spec: dict) -> dict:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    try:
        res = aggregate(df, spec)
    except QueryError as e:
        raise HTTPException(422, str(e)) from None
    res["dataset"] = {"id": ds.id, "name": ds.name, "version": v.version}
    return res
