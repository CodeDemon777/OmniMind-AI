from collections import Counter
import csv
import math
from pathlib import Path
import statistics
from typing import Any

import openpyxl


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    s = str(value).strip()
    return s == "" or s.lower() in {"na", "n/a", "null", "none", "nan"}


def _try_float(value: Any) -> float | None:
    if _is_missing(value):
        return None
    s = str(value).strip().replace(",", "")
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def load_tabular_data(path: Path, file_type: str) -> tuple[list[str], list[list[str]]]:
    """Safely load CSV or XLSX rows as (headers, string_rows)."""
    ext = file_type.lower()
    if ext == ".csv":
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = path.read_text(encoding="latin-1", errors="replace")
        reader = csv.reader(text.splitlines())
        all_rows = [r for r in reader if any(cell.strip() for cell in r)]
        if not all_rows:
            return [], []
        headers = [h.strip() or f"col_{i+1}" for i, h in enumerate(all_rows[0])]
        rows: list[list[str]] = []
        width = len(headers)
        for raw in all_rows[1:]:
            padded = [c.strip() for c in raw[:width]] + [""] * max(0, width - len(raw))
            rows.append(padded)
        return headers, rows

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        all_rows = []
        for r in ws.iter_rows(values_only=True):
            if any(v is not None and str(v).strip() != "" for v in r):
                all_rows.append(["" if v is None else str(v).strip() for v in r])
        wb.close()
        if not all_rows:
            return [], []
        headers = [h or f"col_{i+1}" for i, h in enumerate(all_rows[0])]
        width = len(headers)
        rows = [
            r[:width] + [""] * max(0, width - len(r))
            for r in all_rows[1:]
        ]
        return headers, rows

    raise ValueError(f"Unsupported dataset format: {ext}")


def _infer_type(values: list[str]) -> str:
    non_missing = [v for v in values if not _is_missing(v)]
    if not non_missing:
        return "empty"
    if all(v.lower() in {"true", "false", "yes", "no", "0", "1"} for v in non_missing) and not all(
        v in {"0", "1"} for v in non_missing
    ):
        return "boolean"
    nums = [_try_float(v) for v in non_missing]
    if all(n is not None for n in nums):
        if all(float(n).is_integer() and "." not in v for n, v in zip(nums, non_missing, strict=True)):
            return "integer"
        return "float"
    return "string"


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return round(num / (den_x * den_y), 4)


def profile_dataset(path: Path, file_type: str) -> dict[str, Any]:
    headers, rows = load_tabular_data(path, file_type)
    if not headers:
        raise ValueError("Dataset contains no headers or rows.")

    row_count = len(rows)
    seen_rows: set[tuple[str, ...]] = set()
    dup_count = 0
    for r in rows:
        t = tuple(r)
        if t in seen_rows:
            dup_count += 1
        else:
            seen_rows.add(t)

    columns_profile: list[dict[str, Any]] = []
    numeric_cols: dict[str, list[float | None]] = {}
    total_outliers = 0

    for idx, col in enumerate(headers):
        col_vals = [r[idx] for r in rows]
        missing = sum(1 for v in col_vals if _is_missing(v))
        non_missing = [v for v in col_vals if not _is_missing(v)]
        dtype = _infer_type(col_vals)
        unique_count = len(set(non_missing))

        col_info: dict[str, Any] = {
            "name": col,
            "dtype": dtype,
            "missing_count": missing,
            "missing_pct": round((missing / row_count * 100.0) if row_count else 0.0, 2),
            "unique_count": unique_count,
            "top_values": [
                {"value": k, "count": v}
                for k, v in Counter(non_missing).most_common(5)
            ],
        }

        if dtype in ("integer", "float"):
            parsed_all = [_try_float(v) for v in col_vals]
            nums = sorted(n for n in parsed_all if n is not None)
            numeric_cols[col] = parsed_all
            if nums:
                mean_val = statistics.mean(nums)
                median_val = statistics.median(nums)
                std_val = statistics.pstdev(nums) if len(nums) > 1 else 0.0
                q1 = nums[len(nums) // 4]
                q3 = nums[(len(nums) * 3) // 4]
                iqr = q3 - q1
                low = q1 - 1.5 * iqr
                high = q3 + 1.5 * iqr
                outliers = sum(1 for n in nums if n < low or n > high) if iqr > 0 else 0
                total_outliers += outliers
                col_info["stats"] = {
                    "min": round(min(nums), 4),
                    "max": round(max(nums), 4),
                    "mean": round(mean_val, 4),
                    "median": round(median_val, 4),
                    "std": round(std_val, 4),
                    "sum": round(sum(nums), 4),
                    "outliers": outliers,
                }

        columns_profile.append(col_info)

    # Pearson correlation matrix across numeric columns (up to 8 columns)
    num_names = list(numeric_cols.keys())[:8]
    correlations: list[dict[str, Any]] = []
    for i, a in enumerate(num_names):
        row_map: dict[str, float | None] = {}
        for j, b in enumerate(num_names):
            if i == j:
                row_map[b] = 1.0
            else:
                pairs = [
                    (x, y)
                    for x, y in zip(numeric_cols[a], numeric_cols[b], strict=True)
                    if x is not None and y is not None
                ]
                xs = [p[0] for p in pairs]
                ys = [p[1] for p in pairs]
                row_map[b] = _pearson(xs, ys)
        correlations.append({"column": a, "values": row_map})

    preview_rows = [
        dict(zip(headers, r, strict=True))
        for r in rows[:15]
    ]

    return {
        "row_count": row_count,
        "column_count": len(headers),
        "duplicate_row_count": dup_count,
        "outlier_count": total_outliers,
        "headers": headers,
        "columns": columns_profile,
        "numeric_columns": num_names,
        "correlations": correlations,
        "preview_rows": preview_rows,
    }


def clean_dataset_to_csv(
    src_path: Path,
    src_type: str,
    dst_path: Path,
    *,
    drop_duplicates: bool = True,
    fill_missing: str = "mean_mode",  # none | mean_mode | drop_rows
) -> dict[str, Any]:
    headers, rows = load_tabular_data(src_path, src_type)
    original_count = len(rows)

    if drop_duplicates:
        seen: set[tuple[str, ...]] = set()
        deduped: list[list[str]] = []
        for r in rows:
            t = tuple(r)
            if t not in seen:
                seen.add(t)
                deduped.append(r)
        rows = deduped

    if fill_missing == "drop_rows":
        rows = [r for r in rows if not any(_is_missing(c) for c in r)]
    elif fill_missing == "mean_mode":
        for idx in range(len(headers)):
            col_vals = [r[idx] for r in rows]
            dtype = _infer_type(col_vals)
            if dtype in ("integer", "float"):
                nums = [n for n in (_try_float(v) for v in col_vals) if n is not None]
                fill_val = f"{round(statistics.mean(nums), 2)}" if nums else "0"
            else:
                non_m = [v for v in col_vals if not _is_missing(v)]
                fill_val = Counter(non_m).most_common(1)[0][0] if non_m else "Unknown"
            for r in rows:
                if _is_missing(r[idx]):
                    r[idx] = fill_val

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with dst_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)

    return {
        "original_rows": original_count,
        "cleaned_rows": len(rows),
        "rows_removed": original_count - len(rows),
        "new_profile": profile_dataset(dst_path, ".csv"),
    }
