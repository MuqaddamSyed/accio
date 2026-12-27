"""Database engine, session management, and dataset seeding."""

from __future__ import annotations

import json
from collections.abc import Generator

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base, Dish, Restaurant

_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def seed_data(db: Session) -> dict[str, int]:
    """Idempotently seed restaurants (R001-R120) and dishes (D0001-D3000)."""
    existing_r = db.scalar(select(Restaurant.id).limit(1))
    existing_d = db.scalar(select(Dish.id).limit(1))
    if existing_r and existing_d:
        return {"restaurants": 0, "dishes": 0}

    restaurants_path = settings.data_dir / "restaurants.json"
    dishes_path = settings.data_dir / "dishes.json"

    restaurants_raw = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_raw = json.loads(dishes_path.read_text(encoding="utf-8"))

    r_count = 0
    if not existing_r:
        restaurants = [
            Restaurant(
                id=item["id"],
                name=item["name"],
                city=item["city"],
                cuisine=item["cuisine"],
                description=item.get("description", ""),
                lat=float(item["lat"]),
                lng=float(item["lng"]),
                rating=float(item["rating"]),
                open_hours=item.get("open_hours", "10:00-23:00"),
                is_open=bool(item.get("is_open", True)),
                price_band=int(item.get("price_band", 2)),
            )
            for item in restaurants_raw
        ]
        db.add_all(restaurants)
        r_count = len(restaurants)

    d_count = 0
    if not existing_d:
        dishes = [
            Dish(
                id=item["id"],
                restaurant_id=item["restaurant_id"],
                name=item["name"],
                veg_type=item["veg_type"],
                jain_friendly=bool(item.get("jain_friendly", False)),
                spice_level=int(item.get("spice_level", 2)),
                allergens=list(item.get("allergens", [])),
                price=int(item["price"]),
                prep_minutes=int(item.get("prep_minutes", 15)),
                rating=float(item.get("rating", 4.0)),
            )
            for item in dishes_raw
        ]
        db.add_all(dishes)
        d_count = len(dishes)

    db.commit()
    return {"restaurants": r_count, "dishes": d_count}
