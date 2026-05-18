"""Build random cannabis sample dicts compatible with ``build_cannabis_table``."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Any

_PRODUCT_TYPES = ("flower", "pre-roll", "edible", "concentrate", "topical")
_CANNABIS_TYPES = ("Sativa", "Hybrid", "Indica")
_EXTRACTION_METHODS = ("chemical", "physical")

_SIZE_WORDS = (
    "tiny",
    "minute",
    "petite",
    "compact",
    "modest",
    "ample",
    "grand",
    "vast",
    "immense",
    "towering",
    "microscopic",
    "minuscule",
    "substantial",
    "capacious",
    "expansive",
)

_COLOR_WORDS = (
    "blue",
    "azure",
    "amethyst",
    "crimson",
    "jade",
    "amber",
    "violet",
    "scarlet",
    "emerald",
    "indigo",
    "cerulean",
    "vermilion",
    "ochre",
    "magenta",
    "teal",
)

_FEELING_WORDS = (
    "calm",
    "joy",
    "serenity",
    "bliss",
    "ease",
    "comfort",
    "wonder",
    "peace",
    "delight",
    "warmth",
    "clarity",
    "harmony",
    "tranquility",
    "euphoria",
    "contentment",
)


def _uniform_0_4() -> float:
    return round(random.uniform(0.0, 4.0), 2)


def _product_rating() -> float:
    x = random.gauss(3.2, 0.45)
    x = max(1.0, min(5.0, x))
    return round(x, 1)


def _product_name() -> str:
    return " ".join(
        (
            random.choice(_SIZE_WORDS),
            random.choice(_COLOR_WORDS),
            random.choice(_FEELING_WORDS),
        )
    )


def build_cannabis_sample_dict() -> dict[str, Any]:
    """Return one random sample dict for :func:`build_cannabis_table.build_cannabis_table`."""
    now = datetime.now(timezone.utc)
    ts = now.isoformat()
    return {
        "id": str(uuid.uuid4()),
        "terpene_profile": _uniform_0_4(),
        "product_type": random.choice(_PRODUCT_TYPES),
        "cannabis_type": random.choice(_CANNABIS_TYPES),
        "extraction_method": random.choice(_EXTRACTION_METHODS),
        "thc": _uniform_0_4(),
        "cbd": _uniform_0_4(),
        "cbg": _uniform_0_4(),
        "created_at": ts,
        "updated_at": ts,
        "product_name": _product_name(),
        "product_description": "tbd",
        "product_image": "tbd",
        "product_price": round(random.uniform(5.0, 40.0), 2),
        "product_category": "tbd",
        "product_subcategory": "tbd",
        "product_tags": "tbd",
        "product_reviews": "tbd",
        "product_rating": _product_rating(),
    }
