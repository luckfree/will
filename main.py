#!/usr/bin/env python3
"""Entry point; builds the cannabis samples SQLite table."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from cannabis_sample_dict import build_cannabis_sample_dict
from build_cannabis_table import (
    build_cannabis_table,
    build_reviews_table,
    build_store_inventory_table,
    build_stores_table,
    build_users_table,
    user_row_as_recommendation_query,
)
from product_similarity import three_most_similar_products

def main() -> None:
    # conn = sqlite3.connect(":memory:")

    path = _SRC / "cannabis_samples_new.db"
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    samples = [build_cannabis_sample_dict() for _ in range(10)]
    ts = "2026-01-01T00:00:00+00:00"

    def _user_row(name: str, *, with_profile: bool = False) -> dict[str, object]:
        row: dict[str, object] = {
            "id": f"user-{name}",
            "email": f"{name}@example.com",
            "display_name": name,
            "created_at": ts,
            "updated_at": ts,
        }
        if with_profile:
            row.update(
                {
                    "terpene_profile": 0.5,
                    "product_type": "flower",
                    "cannabis_type": "Sativa",
                    "extraction_method": "chemical",
                    "thc": 0.5,
                    "cbd": 0.5,
                    "profile_updated_at": ts,
                }
            )
        return row

    seed_users = [
        _user_row("eric"),
        _user_row("will"),
        _user_row("demo", with_profile=True),
        _user_row("guest"),
    ]
    demo_user = seed_users[2]

    demo_stores = [
        {
            "id": "store-north",
            "name": "Northside Collective",
            "created_at": ts,
            "updated_at": ts,
        },
        {
            "id": "store-east",
            "name": "Eastside Greens",
            "created_at": ts,
            "updated_at": ts,
        },
    ]
    inventory_rows: list[dict] = []
    for p in samples[:6]:
        inventory_rows.append(
            {"store_id": "store-north", "product_id": p["id"], "quantity": 10}
        )
    for p in samples[4:]:
        inventory_rows.append(
            {"store_id": "store-east", "product_id": p["id"], "quantity": 8}
        )

    print(f"Samples: {samples}")
    try:
        build_cannabis_table(conn, samples)
        build_users_table(conn, seed_users)
        build_stores_table(conn, demo_stores)
        build_store_inventory_table(conn, inventory_rows)
        build_reviews_table(
            conn,
            [
                {
                    "product_id": samples[0]["id"],
                    "user_id": demo_user["id"],
                    "review_text": "Great sample review.",
                    "rating": 5,
                }
            ],
        )
    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

    conn = sqlite3.connect(path)
    try:
        d_sample = user_row_as_recommendation_query(demo_user)
        ret = three_most_similar_products(d_sample, db_path=path)
        print(ret)
    finally:
        conn.close()

if __name__ == "__main__":
    main()
