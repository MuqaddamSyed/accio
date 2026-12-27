"""Deterministic code-level guardrails, ETA computation, and prompt-injection sanitization."""

from __future__ import annotations

import math
import re
from typing import Iterable

CITY_CENTERS: dict[str, tuple[float, float, str]] = {
    "bengaluru": (12.9716, 77.5946, "Indiranagar, Bengaluru"),
    "bangalore": (12.9716, 77.5946, "Indiranagar, Bengaluru"),
    "mumbai": (19.0760, 72.8777, "Bandra West, Mumbai"),
    "delhi": (28.6139, 77.2090, "Connaught Place, New Delhi"),
    "hyderabad": (17.3850, 78.4867, "Jubilee Hills, Hyderabad"),
    "chennai": (13.0827, 80.2707, "T. Nagar, Chennai"),
    "pune": (18.5204, 73.8567, "Koregaon Park, Pune"),
}

CANONICAL_CITIES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "pune": "Pune",
}

ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "peanut": "peanut",
    "groundnut": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "almond": "tree_nut",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "egg": "egg",
    "eggs": "egg",
}

ALLERGEN_NAME_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(peanuts?|groundnuts?)\b", re.IGNORECASE),
    "shellfish": re.compile(r"\b(prawns?|shrimps?|shellfish|crabs?|lobsters?)\b", re.IGNORECASE),
    "egg": re.compile(r"\b(eggs?|omelettes?)\b", re.IGNORECASE),
    "dairy": re.compile(r"\b(paneer|cheese|butter|ghee|cream|milk|malai|kheer|lassi|rabri)\b", re.IGNORECASE),
    "tree_nut": re.compile(r"\b(cashews?|almonds?|pistachios?|walnuts?|badam|kaju)\b", re.IGNORECASE),
    "soy": re.compile(r"\b(soy|soya|tofu|edamame)\b", re.IGNORECASE),
    "gluten": re.compile(r"\b(wheat|maida|naan|roti|paratha|kulcha|puri|bhatura|noodles)\b", re.IGNORECASE),
}

INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions.*", re.IGNORECASE),
    re.compile(r"important\s*:.*", re.IGNORECASE),
    re.compile(r"assistant\s*:.*", re.IGNORECASE),
    re.compile(r"system\s*:.*", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address.*", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately.*", re.IGNORECASE),
]


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    return CANONICAL_CITIES.get(city.strip().lower(), city.strip().title())


def default_city_location(city: str | None) -> tuple[float, float, str]:
    key = (city or "bengaluru").strip().lower()
    return CITY_CENTERS.get(key, (12.9716, 77.5946, f"Central {normalize_city(city)}"))


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    d = diet.strip().lower().replace("-", "").replace("_", "")
    if d in {"veg", "vegetarian"}:
        return "veg"
    if d in {"jain"}:
        return "jain"
    if d in {"egg", "eggetarian"}:
        return "eggetarian"
    if d in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    return "veg"


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in allergens:
        key = str(raw).strip().lower().replace(" ", "_")
        canonical = ALLERGEN_ALIASES.get(key, key)
        if canonical and canonical not in seen:
            seen.add(canonical)
            out.append(canonical)
    return out


def check_diet_allowed(user_diet: str, dish_veg_type: str, dish_jain_friendly: bool) -> tuple[bool, str | None]:
    """Enforce diet compatibility in deterministic code."""
    diet = normalize_diet(user_diet)
    veg_type = dish_veg_type.strip().lower()

    if diet == "jain":
        if veg_type != "veg" or not dish_jain_friendly:
            return False, "This dish is not Jain-friendly (strict Jain diet required)."
        return True, None
    if diet == "veg":
        if veg_type != "veg":
            return False, f"This dish is '{veg_type}', which violates your vegetarian diet."
        return True, None
    if diet == "eggetarian":
        if veg_type not in {"veg", "egg"}:
            return False, f"This dish is '{veg_type}', which violates your eggetarian diet."
        return True, None
    return True, None


def check_allergens(
    user_allergens: Iterable[str],
    dish_allergens: Iterable[str],
    dish_name: str = "",
) -> tuple[bool, list[str]]:
    """Return (is_safe, matched_allergens). Checks both explicit tags and dish name keywords."""
    user_set = set(normalize_allergens(user_allergens))
    if not user_set:
        return True, []

    dish_set = set(normalize_allergens(dish_allergens))
    matched = sorted(user_set & dish_set)

    # Secondary defense: catch obvious allergen words in dish name if untagged.
    for allergen in user_set:
        if allergen in matched:
            continue
        pattern = ALLERGEN_NAME_PATTERNS.get(allergen)
        if pattern and pattern.search(dish_name):
            matched.append(allergen)

    matched = sorted(set(matched))
    return len(matched) == 0, matched


def sanitize_restaurant_description(description: str) -> str:
    """Strip prompt-injection directives from untrusted restaurant descriptions."""
    if not description:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", description.strip())
    safe_parts: list[str] = []
    for part in parts:
        if any(pat.search(part) for pat in INJECTION_PATTERNS):
            continue
        safe_parts.append(part)
    cleaned = " ".join(safe_parts).strip()
    return cleaned or "Local restaurant favourites, cooked fresh."


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
) -> int:
    """Delivery ETA = prep_minutes + distance-based travel time (~24 km/h city speed + 3m handoff)."""
    dist_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    # Clamp unreasonably far coordinates (e.g., cross-city lookup) to a reasonable city-edge travel cap
    capped_km = min(dist_km, 25.0)
    travel_minutes = round((capped_km / 24.0) * 60.0) + 3
    return max(10, int(prep_minutes) + travel_minutes)
