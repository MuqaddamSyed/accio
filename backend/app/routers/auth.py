"""Auth, profile, and automated eval token endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.guardrails import default_city_location, normalize_allergens, normalize_city, normalize_diet
from app.models import User
from app.schemas import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
)
from app.security import (
    create_access_token,
    create_eval_user,
    get_current_user,
    get_user_by_email,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


def _to_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        city=user.city,
        address=user.address,
        lat=user.lat,
        lng=user.lng,
        diet=user.diet,
        allergens=list(user.allergens or []),
        budget=user.budget,
        preferences=dict(user.preferences or {}),
    )


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    if get_user_by_email(db, email):
        raise HTTPException(status_code=409, detail="Email is already registered.")

    city = normalize_city(payload.city)
    lat, lng, default_addr = default_city_location(city)
    user = User(
        id=f"usr_{uuid.uuid4().hex[:12]}",
        email=email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip() or "Twiggy Foodie",
        city=city,
        address=(payload.address or default_addr).strip(),
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        budget=payload.budget,
        preferences={"favorite_cuisines": [], "order_count": 0, "past_restaurants": {}},
        is_eval=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(token=create_access_token(user), user=_to_profile(user))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = get_user_by_email(db, payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return AuthResponse(token=create_access_token(user), user=_to_profile(user))


@router.post("/eval/token", response_model=EvalTokenResponse)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """Create a fresh isolated user with the requested profile and return a bearer token."""
    user, token = create_eval_user(
        db,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        budget=payload.budget,
        address=payload.address,
    )
    return EvalTokenResponse(
        token=token,
        user_id=user.id,
        profile=_to_profile(user).model_dump(),
    )


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(user: User = Depends(get_current_user)) -> UserProfileResponse:
    return _to_profile(user)


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if payload.name is not None:
        user.name = payload.name.strip() or user.name
    if payload.city is not None:
        city = normalize_city(payload.city)
        lat, lng, default_addr = default_city_location(city)
        user.city = city
        user.lat = lat
        user.lng = lng
        if payload.address is None:
            user.address = default_addr
    if payload.address is not None:
        user.address = payload.address.strip() or user.address
    if payload.diet is not None:
        user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        user.allergens = normalize_allergens(payload.allergens)
    if payload.budget is not None:
        user.budget = payload.budget

    db.commit()
    db.refresh(user)
    return _to_profile(user)
