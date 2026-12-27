"""Pydantic request and response schemas for REST API and internal contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)
    name: str = Field(default="Twiggy Foodie", max_length=120)
    city: str = Field(default="Bengaluru", max_length=64)
    address: str | None = Field(default=None, max_length=255)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=50, le=50000)


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50, le=100000)
    address: str | None = None


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: dict[str, Any]


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=50, le=100000)


class UserProfileResponse(BaseModel):
    id: str
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: str
    allergens: list[str]
    budget: int
    preferences: dict[str, Any]


class AuthResponse(BaseModel):
    token: str
    user: UserProfileResponse


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False


class UpdateCartRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class GroupCreateRequest(BaseModel):
    restaurant_id: str | None = None


class GroupAddItemRequest(BaseModel):
    contributor_name: str = Field(..., min_length=1, max_length=80)
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = None
    confirmed_high_value: bool = False
    weather_hint: str | None = None
    local_hour: int | None = Field(default=None, ge=0, le=23)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    cart: dict[str, Any]
    pending_confirmation: dict[str, Any] | None = None
    active_order: dict[str, Any] | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    mode: str = "groq"
    model: str = ""
    created_at: datetime | None = None
