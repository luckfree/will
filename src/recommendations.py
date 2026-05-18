"""Build similarity queries from reviews and users; DB helpers for the Streamlit app."""

from __future__ import annotations

import sqlite3
from typing import Any, Mapping

from build_cannabis_table import USER_SIMILARITY_KEYS

_NUMERIC_PROFILE = ("terpene_profile", "thc", "cbd")
_CATEGORICAL_PROFILE = ("product_type", "cannabis_type", "extraction_method")


def _weighted_mean(value_weight_pairs: list[tuple[float, float]]) -> float | None:
    den = 0.0
    num = 0.0
    for val, w in value_weight_pairs:
        if w <= 0:
            continue
        num += val * w
        den += w
    if den <= 0:
        return None
    return num / den


def _weighted_mode_string(value_weight_pairs: list[tuple[str, float]]) -> str | None:
    tally: dict[str, float] = {}
    for val, w in value_weight_pairs:
        if w <= 0:
            continue
        tally[val] = tally.get(val, 0.0) + w
    if not tally:
        return None
    return max(tally.items(), key=lambda kv: kv[1])[0]


def recommendation_query_from_reviews(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    products_table: str = "products",
    reviews_table: str = "reviews",
) -> dict[str, Any] | None:
    """Aggregate reviewed products into a profile dict (same keys as similarity query).

    Rows are weighted by ``rating``. Numeric columns use weighted means over
    non-null values; categoricals use weighted mode. Returns ``None`` if the user
    has no reviews joined to products.
    """
    cur = conn.execute(
        f"""
        SELECT r.rating AS rating,
               p.terpene_profile AS terpene_profile,
               p.thc AS thc,
               p.cbd AS cbd,
               p.product_type AS product_type,
               p.cannabis_type AS cannabis_type,
               p.extraction_method AS extraction_method
        FROM {reviews_table} r
        JOIN {products_table} p ON p.id = r.product_id
        WHERE r.user_id = ?
        """,
        (user_id,),
    )
    rows = cur.fetchall()
    if not rows:
        return None

    out: dict[str, Any] = {}

    for col in _NUMERIC_PROFILE:
        pairs: list[tuple[float, float]] = []
        for r in rows:
            w = float(r["rating"])
            raw = r[col]
            if raw is None:
                continue
            try:
                fv = float(raw)
            except (TypeError, ValueError):
                continue
            pairs.append((fv, w))
        out[col] = _weighted_mean(pairs)

    for col in _CATEGORICAL_PROFILE:
        pairs_s: list[tuple[str, float]] = []
        for r in rows:
            w = float(r["rating"])
            raw = r[col]
            if raw is None:
                continue
            pairs_s.append((str(raw), w))
        out[col] = _weighted_mode_string(pairs_s)

    return out


def resolve_recommendation_query_for_user(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    users_table: str = "users",
    products_table: str = "products",
    reviews_table: str = "reviews",
) -> dict[str, Any]:
    """Merge review-derived profile with ``users`` row (cold-start fallback).

    Each key in :data:`USER_SIMILARITY_KEYS` is filled from aggregated reviews when
    that field is non-null after aggregation; otherwise the user's stored profile
    value is used (possibly ``None``).
    """
    conn.row_factory = sqlite3.Row
    cur = conn.execute(
        f'SELECT * FROM "{users_table}" WHERE id = ?',
        (user_id,),
    )
    user_row = cur.fetchone()
    if user_row is None:
        raise ValueError(f"unknown user_id {user_id!r}")

    user: Mapping[str, Any] = dict(user_row)
    base = {k: user.get(k) for k in USER_SIMILARITY_KEYS}

    agg = recommendation_query_from_reviews(
        conn,
        user_id,
        products_table=products_table,
        reviews_table=reviews_table,
    )
    if agg is None:
        return base

    merged: dict[str, Any] = {}
    for k in USER_SIMILARITY_KEYS:
        av = agg.get(k)
        merged[k] = av if av is not None else base.get(k)
    return merged


def recommendation_profile_is_empty(query: Mapping[str, Any]) -> bool:
    """True when every similarity field is missing (``None``)."""
    return all(query.get(k) is None for k in USER_SIMILARITY_KEYS)


def fetch_users(conn: sqlite3.Connection, *, users_table: str = "users") -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f'''
        SELECT id, display_name, email FROM "{users_table}"
        ORDER BY display_name COLLATE NOCASE, email COLLATE NOCASE
        '''
    ).fetchall()
    return [dict(r) for r in rows]


def fetch_product(
    conn: sqlite3.Connection,
    product_id: str,
    *,
    products_table: str = "products",
) -> dict[str, Any] | None:
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        f'SELECT * FROM "{products_table}" WHERE id = ?',
        (product_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def fetch_product_reviews(
    conn: sqlite3.Connection,
    product_id: str,
    *,
    reviews_table: str = "reviews",
    users_table: str = "users",
) -> list[dict[str, Any]]:
    """All reviews for a product, with reviewer display name and email."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"""
        SELECT r.id AS review_id,
               r.rating,
               r.review_text,
               r.created_at,
               u.id AS user_id,
               u.display_name,
               u.email
        FROM "{reviews_table}" r
        JOIN "{users_table}" u ON u.id = r.user_id
        WHERE r.product_id = ?
        ORDER BY r.created_at DESC
        """,
        (product_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def fetch_user_product_review(
    conn: sqlite3.Connection,
    user_id: str,
    product_id: str,
    *,
    reviews_table: str = "reviews",
) -> dict[str, Any] | None:
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        f"""
        SELECT rating, review_text, created_at
        FROM "{reviews_table}"
        WHERE user_id = ? AND product_id = ?
        """,
        (user_id, product_id),
    ).fetchone()
    return dict(row) if row is not None else None


def fetch_products(
    conn: sqlite3.Connection,
    *,
    products_table: str = "products",
) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f'''
        SELECT id, product_name FROM "{products_table}"
        ORDER BY product_name COLLATE NOCASE
        '''
    ).fetchall()
    return [dict(r) for r in rows]


def fetch_stores(conn: sqlite3.Connection, *, stores_table: str = "stores") -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f'''
        SELECT id, name FROM "{stores_table}"
        ORDER BY name COLLATE NOCASE
        '''
    ).fetchall()
    return [dict(r) for r in rows]


def fetch_reviewed_product_ids(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    reviews_table: str = "reviews",
) -> set[str]:
    cur = conn.execute(
        f'SELECT DISTINCT product_id FROM "{reviews_table}" WHERE user_id = ?',
        (user_id,),
    )
    return {str(r[0]) for r in cur.fetchall()}


def fetch_store_product_ids_in_stock(
    conn: sqlite3.Connection,
    store_id: str,
    *,
    inventory_table: str = "store_inventory",
    min_quantity: int = 1,
) -> list[str]:
    cur = conn.execute(
        f'''
        SELECT product_id FROM "{inventory_table}"
        WHERE store_id = ? AND quantity >= ?
        ''',
        (store_id, min_quantity),
    )
    return [str(r[0]) for r in cur.fetchall()]


def upsert_review(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    user_id: str,
    rating: int,
    review_text: str | None = None,
    reviews_table: str = "reviews",
) -> None:
    """Insert or replace the row for (user_id, product_id).

    Table must define ``UNIQUE (user_id, product_id)`` so SQLite ``ON CONFLICT``
    applies (see :func:`build_reviews_table`).
    """
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        f"""
        INSERT INTO {reviews_table} (product_id, user_id, rating, review_text)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (user_id, product_id) DO UPDATE SET
            rating = excluded.rating,
            review_text = excluded.review_text
        """,
        (product_id, user_id, int(rating), review_text),
    )
    conn.commit()
