from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, TypeAdapter, field_validator

Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]
TeamName = Annotated[str, Field(min_length=2, max_length=40)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterIn(Strict):
    username: Username
    email: EmailStr
    password: Password


class LoginIn(Strict):
    username: Annotated[str, Field(min_length=1, max_length=255)]  # username or email
    password: Annotated[str, Field(min_length=1, max_length=128)]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    is_admin: bool


class RoomCreateIn(Strict):
    name: Annotated[str, Field(min_length=2, max_length=60)]
    max_players: Annotated[int, Field(ge=2, le=8)] = 4
    team_name: TeamName | None = None
    lot_seconds: Annotated[int, Field(ge=1, le=60)] = 20
    extension_seconds: Annotated[int, Field(ge=1, le=30)] = 15
    max_lot_seconds: Annotated[int, Field(ge=1, le=600)] = 300


class RoomJoinIn(Strict):
    code: Annotated[str, Field(min_length=6, max_length=6)]
    team_name: TeamName | None = None

    @field_validator("code")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


class RoomRef(BaseModel):
    room_id: int
    code: str
    status: str
    team_id: int | None = None


class TicketOut(BaseModel):
    ticket: str
    expires_in: int


class CricketerIn(Strict):
    name: Annotated[str, Field(min_length=2, max_length=60)]
    role: Literal["BATTER", "BOWLER", "WICKETKEEPER", "ALL_ROUNDER"]
    tier: Literal["ELITE", "PRIME", "CORE"]
    rating: Annotated[int, Field(ge=0, le=100)]
    batting: Annotated[int, Field(ge=0, le=100)]
    bowling: Annotated[int, Field(ge=0, le=100)]
    base_price_units: Annotated[int, Field(ge=1, le=40)]
    nation: Annotated[str, Field(min_length=2, max_length=40)]
    franchise: Annotated[str, Field(max_length=12)] = ""
    overseas: bool = False


RequestId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_:.-]+$")]


class PlaceBidMsg(Strict):
    type: Literal["place_bid"]
    lot_id: int
    amount_units: Annotated[int, Field(gt=0, le=100_000)]
    request_id: RequestId


class PassMsg(Strict):
    type: Literal["pass"]
    lot_id: int


class ReadyMsg(Strict):
    type: Literal["ready"]
    ready: bool = True


class SyncMsg(Strict):
    type: Literal["sync"]


class PingMsg(Strict):
    type: Literal["ping"]
    client_time: float | None = None


ClientMessage = TypeAdapter(
    Annotated[PlaceBidMsg | PassMsg | ReadyMsg | SyncMsg | PingMsg, Field(discriminator="type")]
)
