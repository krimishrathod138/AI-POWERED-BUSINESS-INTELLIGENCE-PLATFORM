"""File reading & validation for CSV / XLSX / XLS."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from app.utils.frames import is_text

XLSX_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class IngestionError(ValueError):
    pass


def validate_content(data: bytes, ext: str) -> None:
    """Check file signature matches the declared extension (defends against disguised files)."""
    if not data:
        raise IngestionError("File is empty")
    if ext == ".xlsx" and not data.startswith(XLSX_MAGIC):
        raise IngestionError("File is not a valid .xlsx workbook")
    if ext == ".xls" and not data.startswith(XLS_MAGIC):
        raise IngestionError("File is not a valid .xls workbook")
    if ext == ".csv":
        head = data[:4096]
        if b"\x00" in head or head.startswith((XLSX_MAGIC, XLS_MAGIC)):
            raise IngestionError("File does not look like a text CSV file")


def list_sheets(data: bytes, ext: str) -> list[str]:
    if ext == ".csv":
        return []
    engine = "openpyxl" if ext == ".xlsx" else "xlrd"
    try:
        with pd.ExcelFile(io.BytesIO(data), engine=engine) as xf:
            return [str(s) for s in xf.sheet_names]
    except Exception as e:  # noqa: BLE001
        raise IngestionError(f"Unable to read workbook: {e}") from e


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise IngestionError("Unable to decode CSV text")


HEADER_SCAN_ROWS = 30
_TOTAL_RE = re.compile(r"^\s*(grand\s+)?(sub\s*)?total\b", re.I)


def _is_label(v) -> bool:
    """A cell that looks like a column header: non-empty text that is not a number or date."""
    if not isinstance(v, str) or not v.strip():
        return False
    try:
        float(v.strip().replace(",", ""))
        return False  # numeric text is data, not a label
    except ValueError:
        return True


def detect_header_row(raw: pd.DataFrame) -> int:
    """Index of the header row in a sheet read with header=None.

    Business exports often start with a company name, report title, blank lines or a totals row before the
    real header. The header is the first row (within the first 30) whose non-empty cells are mostly distinct
    text labels and span at least half the width of the widest row.
    """
    head = raw.head(HEADER_SCAN_ROWS)
    fills = head.notna().sum(axis=1)
    widest = int(fills.max()) if len(fills) else 0
    for i, row in head.iterrows():
        vals = [v for v in row.tolist() if not (v is None or (isinstance(v, float) and np.isnan(v)))]
        n = len(vals)
        if n < max(2, 0.5 * widest):
            continue
        labels = [str(v).strip() for v in vals if _is_label(v)]
        if len(labels) / n >= 0.7 and len(set(labels)) == len(labels):
            return int(i)
    return 0


def trim_footer(body: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop totals / summary blocks below the main table. Returns (frame, rows_removed).

    Cut at the first blank row after which most remaining rows are much sparser than typical data rows
    (e.g. a grand-total line and a "Particulars" summary table), then drop trailing 'Total' lines.
    """
    if body.empty:
        return body, 0
    fill = body.notna().sum(axis=1).to_numpy()
    nonblank = fill[fill > 0]
    if nonblank.size == 0:
        return body.iloc[0:0], len(body)
    typical = float(np.median(nonblank))
    end = len(body)
    for i in np.where(fill == 0)[0]:
        rest = fill[i + 1:]
        rest = rest[rest > 0]
        if rest.size == 0:
            end = int(i)
            break
        if (rest >= 0.6 * typical).mean() < 0.5:
            end = int(i)
            break
    out = body.iloc[:end]
    # trailing total lines directly under the data
    while len(out):
        last = out.iloc[-1]
        if any(isinstance(v, str) and _TOTAL_RE.match(v) for v in last.tolist()):
            out = out.iloc[:-1]
        elif last.notna().sum() == 0:
            out = out.iloc[:-1]
        else:
            break
    return out, len(body) - len(out)


def _read_excel_raw(data: bytes, ext: str, sheet: str | None, nrows: int | None) -> pd.DataFrame:
    """Read a worksheet with header=None. calamine (Rust) is ~4x faster than openpyxl; fall back if it fails."""
    fallback = "openpyxl" if ext == ".xlsx" else "xlrd"
    for engine in ("calamine", fallback):
        try:
            return pd.read_excel(io.BytesIO(data), sheet_name=sheet or 0, engine=engine, header=None, nrows=nrows)
        except ImportError:
            continue
        except Exception:  # noqa: BLE001
            if engine == fallback:
                raise
    raise IngestionError("No Excel reader available")


def read_table(data: bytes, ext: str, sheet: str | None = None, nrows: int | None = None) -> pd.DataFrame:
    """Parse a CSV/XLSX/XLS into a DataFrame, locating the real header row and removing footer totals.

    `df.attrs["ingestion"]` records what was skipped so the UI can tell the user.
    """
    try:
        if ext == ".csv":
            text = _decode(data)
            try:
                dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|")
                sep = dialect.delimiter
            except csv.Error:
                sep = ","
            # Find the header among the first lines (rows may be ragged above it).
            first = list(csv.reader(io.StringIO("\n".join(text.splitlines()[:HEADER_SCAN_ROWS])), delimiter=sep))
            width = max((len(r) for r in first), default=0)
            raw_head = pd.DataFrame([r + [None] * (width - len(r)) for r in first]).replace({"": None})
            h = detect_header_row(raw_head) if len(raw_head) else 0
            df = pd.read_csv(io.StringIO(text), sep=sep, skiprows=h, nrows=None if nrows is None else nrows + 50,
                             low_memory=False, skip_blank_lines=False)
            body, removed = trim_footer(df)
            df = body
        else:
            raw = _read_excel_raw(data, ext, sheet, None if nrows is None else nrows + HEADER_SCAN_ROWS + 50)
            raw = raw.dropna(axis=1, how="all")
            if raw.empty:
                raise IngestionError("The worksheet is empty")
            h = detect_header_row(raw)
            header = raw.iloc[h].tolist()
            body = raw.iloc[h + 1:].reset_index(drop=True)
            body.columns = [("" if (v is None or (isinstance(v, float) and np.isnan(v))) else
                             (v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else str(v))) for v in header]
            body, removed = trim_footer(body)
            df = body.infer_objects()
    except IngestionError:
        raise
    except Exception as e:  # noqa: BLE001
        raise IngestionError(f"Unable to parse file: {e}") from e
    if nrows is not None:
        df = df.head(nrows)
    if df.shape[1] == 0:
        raise IngestionError("No columns found in file")
    out = normalize_frame(df)
    out.attrs["ingestion"] = {"header_row": h + 1, "skipped_top_rows": h, "footer_rows_removed": int(removed) if nrows is None else None}
    return out


def _unique_names(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        base = n
        if base in seen:
            seen[base] += 1
            n = f"{base}_{seen[base]}"
        else:
            seen[base] = 0
        out.append(n)
    return out


def normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Make column names clean strings, drop fully-empty columns/rows, coerce obvious types.

    Values are not changed beyond type inference; this is the faithful v1 import.
    """
    df = df.copy()
    cols = []
    for i, c in enumerate(df.columns):
        name = str(c).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{i + 1}"
        cols.append(re.sub(r"\s+", " ", name))
    df.columns = _unique_names(cols)
    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all").reset_index(drop=True)
    for c in df.columns:
        df[c] = infer_column(df[c])
    return df


_DATE_NAME = re.compile(r"(date|time|month|period|day|created|updated|timestamp)", re.I)


def infer_column(s: pd.Series) -> pd.Series:
    if not is_text(s):
        return s
    non_null = s.dropna()
    if non_null.empty:
        return s
    # Strings only from here
    as_str = non_null.astype(str).str.strip()
    # numeric (allow thousands separators / currency symbols)
    cleaned = as_str.str.replace(r"[,$€£₹\s]", "", regex=True)
    num = pd.to_numeric(cleaned, errors="coerce")
    if num.notna().mean() >= 0.98:
        out = pd.to_numeric(s.astype(str).str.strip().str.replace(r"[,$€£₹\s]", "", regex=True), errors="coerce")
        out[s.isna()] = np.nan
        return out
    # datetime
    if _DATE_NAME.search(str(s.name) or "") or as_str.str.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}").mean() > 0.9:
        dt = pd.to_datetime(as_str, errors="coerce", format="mixed")
        if dt.notna().mean() >= 0.95:
            return pd.to_datetime(s, errors="coerce", format="mixed")
    # boolean
    lowered = as_str.str.lower()
    if lowered.isin(["true", "false", "yes", "no"]).all():
        return s.map(lambda v: None if pd.isna(v) else str(v).strip().lower() in ("true", "yes")).astype("boolean")
    return s


def to_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df = df.copy()
    # Parquet requires homogeneous object columns – stringify mixed objects.
    for c in df.columns:
        if is_text(df[c]):
            df[c] = df[c].map(lambda v: None if pd.isna(v) else str(v)).astype(object)
    df.to_parquet(path, index=False)


def read_parquet(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path)
