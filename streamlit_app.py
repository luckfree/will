#!/usr/bin/env python3
"""Streamlit UI: product lookup, reviews, and recommendations."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st
from product_similarity import similar_products
from recommendations import (
    fetch_product,
    fetch_product_reviews,
    fetch_products,
    fetch_reviewed_product_ids,
    fetch_store_product_ids_in_stock,
    fetch_stores,
    fetch_user_product_review,
    fetch_users,
    recommendation_profile_is_empty,
    resolve_recommendation_query_for_user,
    upsert_review,
)


def _default_db_path() -> str:
    return os.environ.get("WILL_DB_PATH", str(_SRC / "cannabis_samples_new.db"))


def _user_label(row: dict) -> str:
    name = row.get("display_name") or ""
    email = row.get("email") or ""
    uid = row.get("id") or ""
    if name and email:
        return f"{name} ({email})"
    if name:
        return f"{name} [{uid}]"
    if email:
        return email
    return uid


_PRODUCT_INFO_FIELDS = (
    ("product_name", "Name"),
    ("product_description", "Description"),
    ("product_price", "Price"),
    ("product_type", "Type"),
    ("cannabis_type", "Cannabis type"),
    ("extraction_method", "Extraction"),
    ("terpene_profile", "Terpene profile"),
    ("thc", "THC"),
    ("cbd", "CBD"),
    ("cbg", "CBG"),
    ("product_category", "Category"),
    ("product_subcategory", "Subcategory"),
    ("product_tags", "Tags"),
    ("product_rating", "Listed rating"),
    ("product_image", "Image"),
    ("created_at", "Created"),
    ("updated_at", "Updated"),
)


def _product_selectbox(
    products: list[dict],
    *,
    key: str,
) -> str | None:
    if not products:
        return None
    pid_list = [p["id"] for p in products]
    pname = {p["id"]: (p.get("product_name") or p["id"]) for p in products}
    return st.selectbox(
        "Product",
        options=pid_list,
        format_func=lambda pid: pname.get(pid, pid),
        key=key,
    )


def _render_product_info(conn: sqlite3.Connection, product_id: str) -> None:
    product = fetch_product(conn, product_id)
    if product is None:
        st.error("Product not found.")
        return

    st.subheader(product.get("product_name") or product_id)
    st.caption(f"ID: `{product_id}`")

    cols = st.columns(2)
    half = (len(_PRODUCT_INFO_FIELDS) + 1) // 2
    for col, field_chunk in zip(
        cols,
        (_PRODUCT_INFO_FIELDS[:half], _PRODUCT_INFO_FIELDS[half:]),
    ):
        with col:
            for key, label in field_chunk:
                val = product.get(key)
                if val is not None and str(val).strip() not in ("", "tbd"):
                    st.markdown(f"**{label}**")
                    st.write(val)

    reviews = fetch_product_reviews(conn, product_id)
    st.divider()
    st.markdown("### Reviews & ratings")

    if not reviews:
        st.info("No reviews for this product yet.")
        return

    ratings = [int(r["rating"]) for r in reviews if r.get("rating") is not None]
    if ratings:
        avg = sum(ratings) / len(ratings)
        c1, c2 = st.columns(2)
        c1.metric("Average rating", f"{avg:.1f} / 5")
        c2.metric("Review count", len(ratings))

    table_rows = []
    for r in reviews:
        who = r.get("display_name") or r.get("email") or r.get("user_id")
        table_rows.append(
            {
                "reviewer": who,
                "rating": r.get("rating"),
                "review": r.get("review_text") or "",
                "submitted": r.get("created_at"),
            }
        )
    st.dataframe(table_rows, hide_index=True, use_container_width=True)


def _render_product_review(
    conn: sqlite3.Connection,
    product_id: str,
    user_id: str,
    user_label: str,
) -> None:
    product = fetch_product(conn, product_id)
    title = (product or {}).get("product_name") or product_id
    st.subheader(f"Review: {title}")
    st.caption(f"Signed in as **{user_label}**")

    existing = fetch_user_product_review(conn, user_id, product_id)
    if existing:
        st.info(
            f"You already reviewed this product "
            f"(rating {existing['rating']}, {existing.get('created_at') or 'saved'}). "
            "Submit again to update."
        )

    default_rating = int(existing["rating"]) if existing and existing.get("rating") else 5
    default_text = (existing.get("review_text") or "") if existing else ""

    rating = st.slider(
        "Your rating",
        min_value=1,
        max_value=5,
        value=default_rating,
        key=f"lookup_rating_{product_id}",
    )
    review_text = st.text_area(
        "Your review (optional)",
        value=default_text,
        height=120,
        key=f"lookup_text_{product_id}",
    )

    if st.button("Submit review", type="primary", key=f"lookup_submit_{product_id}"):
        text = review_text.strip()
        upsert_review(
            conn,
            product_id=product_id,
            user_id=user_id,
            rating=rating,
            review_text=text if text else None,
        )
        st.success("Review saved.")
        st.rerun()


def _rec_rows_table(rows: list[dict]) -> list[dict]:
    cols = (
        "id",
        "product_name",
        "product_type",
        "cannabis_type",
        "extraction_method",
        "terpene_profile",
        "thc",
        "cbd",
        "product_price",
    )
    return [{c: r.get(c) for c in cols} for r in rows]


def main() -> None:
    st.set_page_config(page_title="Product recommendations", layout="wide")

    st.sidebar.header("Connection")
    db_input = st.sidebar.text_input("SQLite database path", value=_default_db_path())
    db_path = Path(db_input).expanduser()

    if not db_path.is_file():
        st.error(f"Database file not found: `{db_path}`")
        st.stop()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    st.sidebar.header("User")
    users = fetch_users(conn)
    if not users:
        conn.close()
        st.warning("No users in the database. Seed users first.")
        st.stop()

    uid_list = [u["id"] for u in users]
    labels = {u["id"]: _user_label(dict(u)) for u in users}
    selected_user_id = st.sidebar.selectbox(
        "Active user",
        options=uid_list,
        format_func=lambda uid: labels.get(uid, uid),
    )

    tab_lookup, tab_recs = st.tabs(["Product lookup", "Recommendations"])

    with tab_lookup:
        st.subheader("Product lookup")

        with st.expander("Filters (reserved)", expanded=False):
            st.caption("Future: category, product type, price — keeps layout compact.")

        products = fetch_products(conn)
        if not products:
            st.warning("No products loaded.")
        else:
            selected_pid = _product_selectbox(products, key="lookup_product_pick")

            action = st.radio(
                "What would you like to do?",
                options=["Get info", "Review"],
                horizontal=True,
                key="lookup_action",
            )

            if action == "Get info":
                _render_product_info(conn, selected_pid)
            else:
                _render_product_review(
                    conn,
                    selected_pid,
                    selected_user_id,
                    labels.get(selected_user_id, selected_user_id),
                )

    with tab_recs:
        st.subheader("Recommendations for the selected user")

        ss = st.session_state
        if ss.get("_rec_active_uid") != selected_user_id:
            ss["_rec_active_uid"] = selected_user_id
            ss.pop("catalog_recs", None)
            ss.pop("catalog_recs_err", None)
            ss.pop("store_recs", None)
            ss.pop("store_recs_err", None)
            ss.pop("store_recs_empty_msg", None)

        try:
            query = resolve_recommendation_query_for_user(conn, selected_user_id)
        except ValueError as e:
            st.error(str(e))
            conn.close()
            st.stop()

        if recommendation_profile_is_empty(query):
            st.warning(
                "This user has no usable profile or review history yet. "
                "Add ratings or fill profile fields on the user row."
            )

        reviewed_ids = fetch_reviewed_product_ids(conn, selected_user_id)

        with st.expander("Resolved similarity profile"):
            st.json(dict(query))

        col_global, col_store = st.columns(2)

        with col_global:
            st.markdown("**Catalog**")
            if st.button("Recommend from full catalog", key="btn_cat"):
                ss.pop("catalog_recs_err", None)
                try:
                    ss["catalog_recs"] = similar_products(
                        query,
                        db_path=db_path,
                        exclude_product_ids=reviewed_ids,
                        limit=10,
                    )
                except (KeyError, ValueError) as e:
                    ss["catalog_recs"] = None
                    ss["catalog_recs_err"] = str(e)

            err_cat = ss.get("catalog_recs_err")
            if err_cat:
                st.warning(err_cat)
            rows_cat = ss.get("catalog_recs")
            if rows_cat is not None:
                st.dataframe(
                    _rec_rows_table(rows_cat),
                    hide_index=True,
                    use_container_width=True,
                )

        with col_store:
            st.markdown("**Store shelf**")
            stores = fetch_stores(conn)
            if not stores:
                st.info("No stores in the database.")
            else:
                store_ids = [s["id"] for s in stores]
                store_labels = {s["id"]: s.get("name") or s["id"] for s in stores}
                selected_store_id = st.selectbox(
                    "Store",
                    options=store_ids,
                    format_func=lambda sid: store_labels.get(sid, sid),
                    key="store_pick",
                )

                if st.button("Recommend from this store", key="btn_store"):
                    ss.pop("store_recs_err", None)
                    ss.pop("store_recs_empty_msg", None)
                    shelf_ids = fetch_store_product_ids_in_stock(conn, selected_store_id)
                    if not shelf_ids:
                        ss["store_recs"] = None
                        ss["store_recs_empty_msg"] = "No in-stock products for this store."
                    else:
                        try:
                            ss["store_recs"] = similar_products(
                                query,
                                db_path=db_path,
                                product_ids=shelf_ids,
                                exclude_product_ids=reviewed_ids,
                                limit=10,
                            )
                        except (KeyError, ValueError) as e:
                            ss["store_recs"] = None
                            ss["store_recs_err"] = str(e)

                msg_empty = ss.get("store_recs_empty_msg")
                if msg_empty:
                    st.info(msg_empty)
                err_st = ss.get("store_recs_err")
                if err_st:
                    st.warning(err_st)
                rows_st = ss.get("store_recs")
                if rows_st is not None:
                    st.dataframe(
                        _rec_rows_table(rows_st),
                        hide_index=True,
                        use_container_width=True,
                    )

    conn.close()


if __name__ == "__main__":
    main()
