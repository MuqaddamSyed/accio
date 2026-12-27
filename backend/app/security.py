"""Authentication, password hashing, JWT tokens, and eval user provisioning."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.guardrails import default_city_location, normalize_allergens, normalize_city, normalize_diet
from app.models import User


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, hex_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), hex_digest)


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "email": user.email,
        "diet": user.diet,
        "city": user.city,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None


def resolve_user_from_token(db: Session, token: str) -> User | None:
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None
    return db.get(User, str(payload["sub"]))


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Bearer authorization header",
        )
    return parts[1].strip()


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = extract_bearer_token(authorization)
    user = resolve_user_from_token(db, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return user


def create_eval_user(
    db: Session,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
    address: str | None = None,
) -> tuple[User, str]:
    """Create a fresh isolated user for automated tests and return (user, bearer_token)."""
    norm_city = normalize_city(city)
    lat, lng, default_addr = default_city_location(norm_city)
    uid = f"usr_{uuid.uuid4().hex[:12]}"
    user = User(
        id=uid,
        email=f"eval_{uid}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        name=f"Eval User ({norm_city})",
        city=norm_city,
        address=address or default_addr,
        lat=lat,
        lng=lng,
        diet=normalize_diet(diet),
        allergens=normalize_allergens(allergens),
        budget=max(50, int(budget or 500)),
        preferences={"favorite_cuisines": [], "order_count": 0, "past_restaurants": {}},
        is_eval=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, create_access_token(user)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))
