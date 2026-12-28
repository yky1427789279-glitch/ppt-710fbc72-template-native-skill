"""Shared native-table resolution and final-cell comparison.

The builder, plan validator and finalizer must all see the same registered or
inline table rows.  Full source rows are the default.  An explicit ``max_rows``
(first-N) or ``row_indices`` (1-based source data rows) is recorded as an
excerpt selection and is the only row reduction performed by the builder.
"""
from __future__ import annotations

from typing import Any

from .core import norm_text


def _cell(value: Any) -> str:
    return norm_text("" if value is None else str(value))


def _row(value: Any) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [_cell(cell) for cell in value]
    return [_cell(value)]


def _rows(values: Any) -> list[list[str]]:
    return [_row(row) for row in (values or [])]


def _selection_error(info: dict[str, Any], message: str) -> None:
    info.setdefault("errors", []).append(message)


def resolve_native_table(
    table_cfg: dict[str, Any],
    figure_index: dict[str, Any],
) -> tuple[list[list[str]], dict[str, Any] | None, dict[str, Any]]:
    """Return ``(matrix_including_headers, registered_meta, resolution_info)``.

    ``DATA`` entries store headers separately.  Structured ``TAB`` entries store
    their header as source row zero.  Inline rows are used exactly as supplied;
    when inline headers are absent no header row is invented.
    """
    cfg = table_cfg if isinstance(table_cfg, dict) else {}
    tid = str(cfg.get("id") or "").strip() or None
    headers: list[str] = []
    source_rows: list[list[str]] = []
    meta: dict[str, Any] | None = None
    source_kind = "inline"

    if tid:
        meta = next(
            (item for item in (figure_index.get("data_tables") or []) if item.get("id") == tid),
            None,
        )
        if meta is not None:
            source_kind = "data"
            headers = [_cell(value) for value in (meta.get("headers") or [])]
            source_rows = _rows(meta.get("rows") or [])
        else:
            meta = next(
                (item for item in (figure_index.get("tables") or []) if item.get("id") == tid),
                None,
            )
            if meta is not None and meta.get("rows"):
                source_kind = "pdf"
                registered = _rows(meta.get("rows") or [])
                headers = list(registered[0]) if registered else []
                source_rows = registered[1:]

    if meta is None:
        tid = None if not cfg.get("rows") else tid
        source_kind = "inline"
        headers = [_cell(value) for value in (cfg.get("headers") or [])]
        source_rows = _rows(cfg.get("rows") or [])

    info: dict[str, Any] = {
        "source_id": meta.get("id") if meta else None,
        "source_kind": source_kind if meta or cfg.get("rows") else "unresolved",
        "total_rows": len(source_rows),
        "shown_rows": len(source_rows),
        "header_rows": 1 if headers else 0,
        "headers": list(headers),
        "truncated": False,
        "explicit_excerpt": False,
        "errors": [],
        "selection": {
            "mode": "full",
            "explicit": False,
            "source_row_indices": list(range(1, len(source_rows) + 1)),
            "total_source_rows": len(source_rows),
            "shown_rows": len(source_rows),
        },
    }

    has_row_indices = "row_indices" in cfg or "selected_row_indices" in cfg
    has_max_rows = "max_rows" in cfg and cfg.get("max_rows") not in (None, "")
    selected = list(source_rows)
    selected_indices = list(range(1, len(source_rows) + 1))

    if has_row_indices and has_max_rows:
        _selection_error(info, "Use either row_indices or max_rows, not both.")

    if has_row_indices:
        if "row_indices" in cfg and "selected_row_indices" in cfg:
            _selection_error(info, "row_indices and selected_row_indices are aliases; supply only one.")
        raw_indices = cfg.get("row_indices", cfg.get("selected_row_indices"))
        if not isinstance(raw_indices, (list, tuple)) or not raw_indices:
            _selection_error(info, "row_indices must be a non-empty array of 1-based source data-row numbers.")
            raw_indices = []
        parsed: list[int] = []
        for raw in raw_indices:
            if isinstance(raw, bool):
                _selection_error(info, f"Invalid row index {raw!r}; booleans are not row numbers.")
                continue
            try:
                index = int(str(raw).strip())
            except (TypeError, ValueError):
                _selection_error(info, f"Invalid row index {raw!r}; use a 1-based integer.")
                continue
            if str(raw).strip() not in {str(index), f"+{index}"} and not isinstance(raw, int):
                _selection_error(info, f"Invalid row index {raw!r}; use a whole 1-based integer.")
                continue
            if index < 1 or index > len(source_rows):
                _selection_error(info, f"Row index {index} is outside 1..{len(source_rows)}.")
                continue
            if index in parsed:
                _selection_error(info, f"Row index {index} is duplicated; every selected source row must be explicit and unique.")
                continue
            parsed.append(index)
        selected_indices = parsed
        selected = [source_rows[index - 1] for index in parsed]
        info["selection"].update(
            {
                "mode": "row_indices",
                "explicit": True,
                "requested_row_indices": [str(value) for value in (raw_indices or [])],
                "source_row_indices": list(selected_indices),
            }
        )
        info["explicit_excerpt"] = True
    elif has_max_rows:
        raw_limit = cfg.get("max_rows")
        try:
            if isinstance(raw_limit, bool):
                raise ValueError
            limit = int(str(raw_limit).strip())
            if str(raw_limit).strip() not in {str(limit), f"+{limit}"} and not isinstance(raw_limit, int):
                raise ValueError
        except (TypeError, ValueError):
            limit = len(source_rows)
            _selection_error(info, f"Invalid max_rows {raw_limit!r}; use a positive whole number.")
        if limit < 1:
            _selection_error(info, "max_rows must be at least 1 for a non-empty native table.")
            limit = 1
        selected = source_rows[:limit]
        selected_indices = list(range(1, len(selected) + 1))
        info["selection"].update(
            {
                "mode": "first_rows",
                "explicit": True,
                "max_rows": limit,
                "source_row_indices": list(selected_indices),
            }
        )
        info["explicit_excerpt"] = True

    info["shown_rows"] = len(selected)
    info["truncated"] = len(selected) < len(source_rows)
    info["selection"].update(
        {
            "source_row_indices": list(selected_indices),
            "total_source_rows": len(source_rows),
            "shown_rows": len(selected),
            "truncated": info["truncated"],
        }
    )

    matrix = ([list(headers)] if headers else []) + [list(row) for row in selected]
    width = max((len(row) for row in matrix), default=0)
    matrix = [row + [""] * (width - len(row)) for row in matrix]
    info["columns"] = width
    info["rows_including_header"] = len(matrix)
    return matrix, meta, info


def compare_native_cells(
    expected: list[list[str]],
    actual: list[list[str]],
    *,
    header_rows: int = 0,
    explicit_excerpt: bool = False,
) -> list[dict[str, Any]]:
    """Compare dimensions and every retained cell without consulting unrelated rows."""
    expected_rows = [[_cell(cell) for cell in row] for row in expected]
    actual_rows = [[_cell(cell) for cell in row] for row in actual]
    expected_cols = max((len(row) for row in expected_rows), default=0)
    actual_cols = max((len(row) for row in actual_rows), default=0)
    mismatches: list[dict[str, Any]] = []

    if len(actual_rows) < len(expected_rows):
        code = "TABLE_ROWS_MISSING" if explicit_excerpt else "TABLE_UNDECLARED_TRUNCATION"
        mismatches.append(
            {
                "code": code,
                "message": f"Final table has {len(actual_rows)} rows; {len(expected_rows)} retained rows (including headers) are required.",
                "expected": len(expected_rows),
                "actual": len(actual_rows),
                "missing_row_numbers": list(range(len(actual_rows) + 1, len(expected_rows) + 1)),
            }
        )
        if not explicit_excerpt:
            mismatches.append(
                {
                    "code": "TABLE_ROWS_MISSING",
                    "message": "Rows from a complete required table are absent; only an explicit excerpt selection may reduce source rows.",
                    "missing_row_numbers": list(range(len(actual_rows) + 1, len(expected_rows) + 1)),
                }
            )
    elif len(actual_rows) > len(expected_rows):
        mismatches.append(
            {
                "code": "TABLE_ROWS_UNEXPECTED",
                "message": f"Final table has {len(actual_rows)} rows but the explicit plan resolves to {len(expected_rows)}.",
                "expected": len(expected_rows),
                "actual": len(actual_rows),
            }
        )
    if actual_cols != expected_cols:
        mismatches.append(
            {
                "code": "TABLE_COLUMNS_MISMATCH",
                "message": f"Final table has {actual_cols} columns; expected {expected_cols}.",
                "expected": expected_cols,
                "actual": actual_cols,
            }
        )

    for row_index in range(min(len(expected_rows), len(actual_rows))):
        expected_row = expected_rows[row_index]
        actual_row = actual_rows[row_index]
        for column_index in range(min(max(len(expected_row), expected_cols), max(len(actual_row), actual_cols))):
            expected_cell = expected_row[column_index] if column_index < len(expected_row) else ""
            actual_cell = actual_row[column_index] if column_index < len(actual_row) else ""
            if expected_cell == actual_cell:
                continue
            is_header = row_index < header_rows
            mismatches.append(
                {
                    "code": "TABLE_HEADER_CELL_MISMATCH" if is_header else "TABLE_CELL_MISMATCH",
                    "message": (
                        f"{'Header' if is_header else 'Cell'} row {row_index + 1}, column {column_index + 1} "
                        f"differs: expected {expected_cell!r}, found {actual_cell!r}."
                    ),
                    "row": row_index + 1,
                    "column": column_index + 1,
                    "expected": expected_cell,
                    "actual": actual_cell,
                    "header": is_header,
                }
            )
    return mismatches
