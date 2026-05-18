"""Find products in SQLite most similar to a query profile by a custom distance."""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any

_NUMERIC = ("terpene_profile", "thc", "cbd")
_CATEGORICAL = ("product_type", "cannabis_type", "extraction_method")
_REQUIRED = _NUMERIC + _CATEGORICAL

_DEFAULT_DB = Path(__file__).resolve().parent / "cannabis_samples_new.db"


def _col_stats(rows: list[dict[str, Any]], col: str) -> tuple[float, float]:
    """Population mean and std dev for ``col`` (NaN / None skipped)."""
    vals: list[float] = []
    for r in rows:
        v = r.get(col)
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isnan(f):
            continue
        vals.append(f)
    if not vals:
        return 0.0, 0.0
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return mean, 0.0
    var = sum((x - mean) ** 2 for x in vals) / len(vals)
    return mean, math.sqrt(var)


def _numeric_component(
    query_val: Any,
    row_val: Any,
    mean: float,
    std: float,
) -> float:
    """|sqrt(z_q) - sqrt(z_r)| with z = |value - mean|/std for the column."""

    def to_float(x: Any) -> float | None:
        if x is None:
            return None
        try:
            f = float(x)
        except (TypeError, ValueError):
            return None
        if math.isnan(f):
            return None
        return f

    qf = to_float(query_val)
    rf = to_float(row_val)
    if qf is None or rf is None:
        return 1.0
    if std < 1e-12:
        return 0.0 if math.isclose(qf, rf, rel_tol=0, abs_tol=1e-9) else 1.0
    z_q = abs(qf - mean) / std
    z_r = abs(rf - mean) / std
    return abs(math.sqrt(z_q) - math.sqrt(z_r))


def _categorical_component(query_val: Any, row_val: Any) -> float:
    if query_val is None and row_val is None:
        return 0.0
    if query_val is None or row_val is None:
        return 0.2
    return 0.0 if str(query_val) == str(row_val) else 0.2


def _distance(
    query: dict[str, Any],
    row: dict[str, Any],
    stats: dict[str, tuple[float, float]],
) -> float:
    total = 0.0
    for col in _NUMERIC:
        mean, std = stats[col]
        total += _numeric_component(query[col], row.get(col), mean, std)
    for col in _CATEGORICAL:
        total += _categorical_component(query.get(col), row.get(col))
    return total


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {k: row[k] for k in row.keys()}


def _ensure_required_keys(query: dict[str, Any]) -> None:
    missing = [k for k in _REQUIRED if k not in query]
    if missing:
        raise KeyError(f"query is missing keys: {missing}")


def _fetch_all_products(
    db_path: Path,
    table_name: str,
) -> list[dict[str, Any]]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(f'SELECT * FROM "{table_name}"')
        rows_raw = cur.fetchall()
    return [_row_to_dict(r) for r in rows_raw]


def _rank_products(
    query: dict[str, Any],
    rows: list[dict[str, Any]],
    stats: dict[str, tuple[float, float]],
) -> list[tuple[float, dict[str, Any]]]:
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in rows:
        d = _distance(query, row, stats)
        scored.append((d, row))
    scored.sort(key=lambda t: t[0])
    return scored


def similar_products(
    query: dict[str, Any],
    *,
    db_path: Path | str | None = None,
    table_name: str = "products",
    product_ids: set[str] | list[str] | frozenset[str] | None = None,
    exclude_product_ids: set[str] | list[str] | frozenset[str] | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return up to ``limit`` product rows ranked by distance to ``query``.

    Numeric μ and σ are computed over the **candidate** rows only: either all
    products in ``table_name``, or the subset whose ``id`` is in ``product_ids``
    (e.g. one store's shelf). This differs from global catalog statistics when
    ``product_ids`` is a small subset.

    ``exclude_product_ids`` removes rows from the ranked output only (e.g.
    products the user already reviewed). μ and σ are computed over the full
    candidate set (``product_ids`` filter applied, exclusion **not** applied), so
    excluded SKUs still influence normalization when they remain on the shelf.

    Raises:
        KeyError: if ``query`` is missing a required similarity key.
        ValueError: if there are no candidate rows matching ``product_ids``, or
            the table is empty.

    Returns:
        Empty list if every candidate is excluded or ``limit`` is 0.
    """
    _ensure_required_keys(query)

    path = Path(db_path) if db_path is not None else _DEFAULT_DB
    all_rows = _fetch_all_products(path, table_name)
    if not all_rows:
        raise ValueError(f"no rows in {table_name!r}")

    id_filter = None if product_ids is None else frozenset(product_ids)
    if id_filter is not None and len(id_filter) == 0:
        return []

    candidates: list[dict[str, Any]] = (
        all_rows
        if id_filter is None
        else [r for r in all_rows if str(r.get("id")) in id_filter]
    )
    if not candidates:
        raise ValueError("no candidate products match product_ids filter")

    exclude = frozenset(exclude_product_ids or ())
    rank_pool = [r for r in candidates if str(r.get("id")) not in exclude]

    stats: dict[str, tuple[float, float]] = {
        col: _col_stats(candidates, col) for col in _NUMERIC
    }

    if limit <= 0 or not rank_pool:
        return []

    ranked = _rank_products(query, rank_pool, stats)
    return [row for _, row in ranked[:limit]]


def three_most_similar_products(
    query: dict[str, Any],
    *,
    db_path: Path | str | None = None,
    table_name: str = "products",
) -> list[dict[str, Any]]:
    """Return the three table rows with minimum distance to ``query``.

    Numeric fields (``terpene_profile``, ``thc``, ``cbd``): for each field, μ and σ
    are the column mean and population standard deviation over non-null values in
    the candidate rows (here: entire ``table_name``). Let z_x = |x - μ| / σ. The
    contribution is |sqrt(z_q) - sqrt(z_r)| for query value *q* and row value
    *r*. If σ ≈ 0, the contribution is 0 when *q* and *r* match and 1 otherwise.

    Categorical fields (``product_type``, ``cannabis_type``, ``extraction_method``):
    contribution is 0 when the query value equals the row value, else 0.2.

    Total distance is the sum of the six contributions. The three rows with the
    smallest total distance are returned as dictionaries, ordered by increasing
    distance.

    Raises:
        KeyError: if ``query`` is missing a required key.
        ValueError: if the table is empty or cannot be read.
    """
    return similar_products(
        query,
        db_path=db_path,
        table_name=table_name,
        limit=3,
    )
