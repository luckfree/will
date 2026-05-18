"""Create an SQLite table for cannabis product samples and insert rows from dicts."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any, Mapping
# from cannabis_sample_dict import build_cannabis_sample_dict


_DEFAULT_TABLE = "products"
_DEFAULT_USERS_TABLE = "users"
_DEFAULT_REVIEWS_TABLE = "reviews"
_DEFAULT_STORES_TABLE = "stores"
_DEFAULT_STORE_INVENTORY_TABLE = "store_inventory"

_COLUMNS = (
    "terpene_profile",
    "product_type",
    "cannabis_type",
    "extraction_method",
    "thc",
    "cbd",
    "cbg",
    "created_at",
    "updated_at",
    "product_name",
    "product_description",
    "product_image",
    "product_price",
    "product_category",
    "product_subcategory",
    "product_tags",
    "product_reviews",
    "product_rating",
)


_USER_PROFILE_AND_ACCOUNT_COLUMNS = (
    "email",
    "display_name",
    "terpene_profile",
    "product_type",
    "cannabis_type",
    "extraction_method",
    "thc",
    "cbd",
    "profile_updated_at",
    "created_at",
    "updated_at",
)

_REVIEWS_DATA_COLUMNS = (
    "product_id",
    "user_id",
    "review_text",
    "rating",
    "created_at",
)

_STORES_COLUMNS = ("name", "created_at", "updated_at")

_STORE_INVENTORY_COLUMNS = ("store_id", "product_id", "quantity", "created_at")


def _enable_foreign_keys(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA foreign_keys = ON")


def build_users_table(
    connection: sqlite3.Connection,
    users: list[dict[str, Any]],
    *,
    table_name: str = _DEFAULT_USERS_TABLE,
) -> str:
    """Create ``table_name`` and insert ``users``.

    Each user row includes account fields and a recommendation profile with the same
    keys used by ``three_most_similar_products`` in ``product_similarity``:
    ``terpene_profile``, ``product_type``, ``cannabis_type``, ``extraction_method``,
    ``thc``, ``cbd``.

    Required keys per user: ``email``. Profile fields may be NULL until the user
    sets preferences. ``id`` is optional (UUID string generated when omitted).
    """
    _enable_foreign_keys(connection)
    print(f"Building table {table_name} with columns (id, {_USER_PROFILE_AND_ACCOUNT_COLUMNS})")
    ddl = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        display_name TEXT,
        terpene_profile REAL CHECK (
            terpene_profile IS NULL
            OR (terpene_profile >= 0 AND terpene_profile <= 4)
        ),
        product_type TEXT CHECK (
            product_type IS NULL OR product_type IN (
                'flower', 'pre-roll', 'edible', 'concentrate', 'topical'
            )
        ),
        cannabis_type TEXT CHECK (
            cannabis_type IS NULL OR cannabis_type IN ('Sativa', 'Hybrid', 'Indica')
        ),
        extraction_method TEXT CHECK (
            extraction_method IS NULL OR extraction_method IN ('chemical', 'physical')
        ),
        thc REAL,
        cbd REAL,
        profile_updated_at TIMESTAMP,
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    );
    """
    connection.execute(ddl)

    for row in users:
        _insert_user(connection, table_name, row)
    connection.commit()
    return table_name


def _insert_user(
    connection: sqlite3.Connection, table_name: str, user: dict[str, Any]
) -> None:
    if "email" not in user or user["email"] is None:
        raise ValueError("each user must include a non-null 'email'")

    sid = user.get("id")
    if sid is None:
        sid = str(uuid.uuid4())

    values: dict[str, Any] = {c: user.get(c) for c in _USER_PROFILE_AND_ACCOUNT_COLUMNS}

    cols: list[str] = ["id"]
    placeholders: list[str] = ["?"]
    params: list[Any] = [str(sid)]

    for col in _USER_PROFILE_AND_ACCOUNT_COLUMNS:
        cols.append(col)
        placeholders.append("?")
        params.append(values[col])

    sql = f'INSERT INTO {table_name} ({", ".join(cols)}) VALUES ({", ".join(placeholders)})'
    connection.execute(sql, params)


def build_reviews_table(
    connection: sqlite3.Connection,
    reviews: list[dict[str, Any]],
    *,
    table_name: str = _DEFAULT_REVIEWS_TABLE,
    products_table: str = _DEFAULT_TABLE,
    users_table: str = _DEFAULT_USERS_TABLE,
) -> str:
    """Create ``table_name`` with FKs to ``products_table`` and ``users_table``.

    Each review needs ``product_id`` (TEXT, product primary key), ``user_id``
    (TEXT, user primary key), ``review_text``, and ``rating`` (1–5).

    ``products_table`` and ``users_table`` must already exist.
    """
    _enable_foreign_keys(connection)
    print(f"Building table {table_name} with columns (id, {_REVIEWS_DATA_COLUMNS})")
    ddl = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        review_text TEXT,
        rating INTEGER CHECK(rating >= 1 AND rating <= 5),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES {products_table}(id),
        FOREIGN KEY (user_id) REFERENCES {users_table}(id),
        UNIQUE (user_id, product_id)
    );
    """
    connection.execute(ddl)

    for review in reviews:
        _insert_review(connection, table_name, review)
    connection.commit()
    return table_name


def _insert_review(
    connection: sqlite3.Connection, table_name: str, review: dict[str, Any]
) -> None:
    if review.get("product_id") is None or review.get("user_id") is None:
        raise ValueError("each review must include 'product_id' and 'user_id'")
    if review.get("rating") is None:
        raise ValueError("each review must include 'rating'")

    cols: list[str] = []
    placeholders: list[str] = []
    params: list[Any] = []

    for col in _REVIEWS_DATA_COLUMNS:
        if col == "created_at" and col not in review:
            continue
        cols.append(col)
        placeholders.append("?")
        params.append(review.get(col))

    if not cols:
        raise ValueError("review has no insertable columns")

    sql = f'INSERT INTO {table_name} ({", ".join(cols)}) VALUES ({", ".join(placeholders)})'
    connection.execute(sql, params)


def build_stores_table(
    connection: sqlite3.Connection,
    stores: list[dict[str, Any]],
    *,
    table_name: str = _DEFAULT_STORES_TABLE,
) -> str:
    """Create ``table_name`` and insert ``stores``.

    Each row: ``id`` (optional UUID), ``name`` (required), optional timestamps.
    """
    _enable_foreign_keys(connection)
    print(f"Building table {table_name} with columns (id, {_STORES_COLUMNS})")
    ddl = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    );
    """
    connection.execute(ddl)

    for row in stores:
        _insert_store(connection, table_name, row)
    connection.commit()
    return table_name


def _insert_store(
    connection: sqlite3.Connection, table_name: str, store: dict[str, Any]
) -> None:
    if not store.get("name"):
        raise ValueError("each store must include a non-null 'name'")

    sid = store.get("id")
    if sid is None:
        sid = str(uuid.uuid4())

    values: dict[str, Any] = {c: store.get(c) for c in _STORES_COLUMNS}

    cols: list[str] = ["id"]
    placeholders: list[str] = ["?"]
    params: list[Any] = [str(sid)]

    for col in _STORES_COLUMNS:
        cols.append(col)
        placeholders.append("?")
        params.append(values[col])

    sql = f'INSERT INTO {table_name} ({", ".join(cols)}) VALUES ({", ".join(placeholders)})'
    connection.execute(sql, params)


def build_store_inventory_table(
    connection: sqlite3.Connection,
    inventory_rows: list[dict[str, Any]],
    *,
    table_name: str = _DEFAULT_STORE_INVENTORY_TABLE,
    stores_table: str = _DEFAULT_STORES_TABLE,
    products_table: str = _DEFAULT_TABLE,
) -> str:
    """Create ``table_name`` linking stores to products.

    Each row needs ``store_id`` and ``product_id``. ``quantity`` defaults to 1 if omitted.
    ``stores_table`` and ``products_table`` must already exist.
    One row per (store_id, product_id) via UNIQUE constraint.
    """
    _enable_foreign_keys(connection)
    print(
        f"Building table {table_name} with columns (id, {_STORE_INVENTORY_COLUMNS})"
    )
    ddl = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_id TEXT NOT NULL,
        product_id TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (store_id) REFERENCES {stores_table}(id),
        FOREIGN KEY (product_id) REFERENCES {products_table}(id),
        UNIQUE (store_id, product_id)
    );
    """
    connection.execute(ddl)

    for row in inventory_rows:
        _insert_store_inventory(connection, table_name, row)
    connection.commit()
    return table_name


def _insert_store_inventory(
    connection: sqlite3.Connection,
    table_name: str,
    row: dict[str, Any],
) -> None:
    if row.get("store_id") is None or row.get("product_id") is None:
        raise ValueError(
            "each inventory row must include non-null 'store_id' and 'product_id'"
        )

    qty = row.get("quantity")
    if qty is None:
        qty = 1

    cols: list[str] = ["store_id", "product_id", "quantity"]
    placeholders: list[str] = ["?", "?", "?"]
    params: list[Any] = [row["store_id"], row["product_id"], int(qty)]

    if "created_at" in row and row["created_at"] is not None:
        cols.append("created_at")
        placeholders.append("?")
        params.append(row["created_at"])

    sql = f'INSERT INTO {table_name} ({", ".join(cols)}) VALUES ({", ".join(placeholders)})'
    connection.execute(sql, params)


def build_cannabis_table(
    connection: sqlite3.Connection,
    samples: list[dict[str, Any]],
    *,
    table_name: str = _DEFAULT_TABLE,
) -> str:
    """Create ``table_name`` with the cannabis sample schema and insert ``samples``.

    Each dictionary may include: ``id`` (if omitted, a UUID is generated),
    ``terpene_profile`` (0–4, stored
    to two decimal places), ``product_type`` (flower, pre-roll, edible, concentrate,
    topical), ``cannabis_type`` (Sativa, Hybrid, Indica), ``extraction_method``
    (chemical, physical), ``thc``, ``cbd``, ``cbg``, ``created_at``, ``updated_at``,
    ``product_name`` (unique), ``product_description``, ``product_image``,
    ``product_price``, ``product_category``, ``product_subcategory``, ``product_tags``,
    ``product_reviews``, ``product_rating``.

    Returns the name of the table created.
    """

    print(f"Building table {table_name} with columns {_COLUMNS}")
    ddl = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id TEXT PRIMARY KEY,
        terpene_profile REAL CHECK (
            terpene_profile IS NULL
            OR (terpene_profile >= 0 AND terpene_profile <= 4)
        ),
        product_type TEXT CHECK (
            product_type IS NULL OR product_type IN (
                'flower', 'pre-roll', 'edible', 'concentrate', 'topical'
            )
        ),
        cannabis_type TEXT CHECK (
            cannabis_type IS NULL OR cannabis_type IN ('Sativa', 'Hybrid', 'Indica')
        ),
        extraction_method TEXT CHECK (
            extraction_method IS NULL OR extraction_method IN ('chemical', 'physical')
        ),
        thc REAL,
        cbd REAL,
        cbg REAL,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        product_name TEXT,
        product_description TEXT,
        product_image TEXT,
        product_price REAL,
        product_category TEXT,
        product_subcategory TEXT,
        product_tags TEXT,
        product_reviews TEXT,
        product_rating REAL
    );
    """
    connection.execute(ddl)

    for row in samples:
        try:
            _insert_sample(connection, table_name, row)
        except Exception as e:
            print(f"Error inserting sample: {e}")
            continue
    connection.commit()
    return table_name


def _insert_sample(
    connection: sqlite3.Connection, table_name: str, sample: dict[str, Any]
) -> None:
    tp = sample.get("terpene_profile")
    if tp is not None:
        tp = round(float(tp), 2)

    values: dict[str, Any] = {c: sample.get(c) for c in _COLUMNS}
    values["terpene_profile"] = tp

    if "product_name" not in sample or sample["product_name"] is None:
        raise ValueError("each sample must include a non-null 'product_name'")

    cols: list[str] = []
    placeholders: list[str] = []
    params: list[Any] = []

    sid = sample.get("id")
    if sid is None:
        sid = str(uuid.uuid4())
    cols.append("id")
    placeholders.append("?")
    params.append(str(sid))

    for col in _COLUMNS:
        cols.append(col)
        placeholders.append("?")
        params.append(values[col])

    sql = f'INSERT INTO {table_name} ({", ".join(cols)}) VALUES ({", ".join(placeholders)})'
    connection.execute(sql, params)


USER_SIMILARITY_KEYS = (
    "terpene_profile",
    "product_type",
    "cannabis_type",
    "extraction_method",
    "thc",
    "cbd",
)


def user_row_as_recommendation_query(user: Mapping[str, Any]) -> dict[str, Any]:
    """Subset of a user row suitable for ``three_most_similar_products``."""
    return {k: user[k] for k in USER_SIMILARITY_KEYS}
