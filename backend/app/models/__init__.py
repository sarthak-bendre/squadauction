# Money columns are integer units, 1 unit = 0.25 crore.

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.timeutil import utcnow


def _ts():
    return DateTime().with_variant(DATETIME(fsp=6), "mysql")


class Base(DeclarativeBase):
    pass


class RoomStatus:
    LOBBY = "LOBBY"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class LotStatus:
    PENDING = "PENDING"
    OPEN = "OPEN"
    SOLD = "SOLD"
    UNSOLD = "UNSOLD"


class Role:
    BATTER = "BATTER"
    BOWLER = "BOWLER"
    WICKETKEEPER = "WICKETKEEPER"
    ALL_ROUNDER = "ALL_ROUNDER"
    ALL = (BATTER, BOWLER, WICKETKEEPER, ALL_ROUNDER)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("status IN ('LOBBY','RUNNING','COMPLETED','CANCELLED')", name="ck_rooms_status"),
        CheckConstraint("version >= 0", name="ck_rooms_version"),
        Index("ix_rooms_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    code: Mapped[str] = mapped_column(String(6), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16), default=RoomStatus.LOBBY)
    version: Mapped[int] = mapped_column(Integer, default=0)
    settings: Mapped[dict] = mapped_column(JSON)
    # short pause before the next lot so clients can show the result
    next_lot_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("room_id", "user_id", name="uq_teams_room_user"),
        UniqueConstraint("room_id", "name", name="uq_teams_room_name"),
        CheckConstraint("budget_units >= 0", name="ck_teams_budget_nonnegative"),
        Index("ix_teams_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(40))
    budget_units: Mapped[int] = mapped_column(Integer)
    is_ready: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    joined_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)


class Cricketer(Base):
    __tablename__ = "cricketers"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 0 AND 100", name="ck_cricketers_rating"),
        CheckConstraint("batting BETWEEN 0 AND 100", name="ck_cricketers_batting"),
        CheckConstraint("bowling BETWEEN 0 AND 100", name="ck_cricketers_bowling"),
        CheckConstraint("base_price_units > 0", name="ck_cricketers_base_price"),
        CheckConstraint(
            "role IN ('BATTER','BOWLER','WICKETKEEPER','ALL_ROUNDER')", name="ck_cricketers_role"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    rating: Mapped[int] = mapped_column(Integer)
    batting: Mapped[int] = mapped_column(Integer)
    bowling: Mapped[int] = mapped_column(Integer)
    base_price_units: Mapped[int] = mapped_column(Integer)
    tier: Mapped[str] = mapped_column(String(12))
    nation: Mapped[str] = mapped_column(String(40))
    # CSK, MI, ... or AUCTION
    franchise: Mapped[str] = mapped_column(String(12), default="", server_default="")
    overseas: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # old players are deactivated rather than deleted since past lots point at them
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Lot(Base):
    __tablename__ = "lots"
    __table_args__ = (
        UniqueConstraint("room_id", "sequence", name="uq_lots_room_sequence"),
        # MySQL has no partial indexes, so this column is room_id while OPEN and NULL otherwise.
        # The unique index on it means one open lot per room.
        UniqueConstraint("open_room_id", name="uq_lots_one_open_per_room"),
        Index("ix_lots_room_status_deadline", "room_id", "status", "deadline"),
        CheckConstraint("status IN ('PENDING','OPEN','SOLD','UNSOLD')", name="ck_lots_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # no ON DELETE CASCADE here, MySQL doesn't allow it on a column used by a generated column
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    cricketer_id: Mapped[int] = mapped_column(ForeignKey("cricketers.id"))
    status: Mapped[str] = mapped_column(String(10), default=LotStatus.PENDING)
    sequence: Mapped[int] = mapped_column(Integer)
    round: Mapped[int] = mapped_column(Integer, default=1)
    highest_bid_id: Mapped[int | None] = mapped_column(
        ForeignKey("bids.id", use_alter=True, name="fk_lots_highest_bid"), nullable=True
    )
    opened_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
    open_room_id: Mapped[int | None] = mapped_column(
        Integer, Computed("(case when status = 'OPEN' then room_id end)", persisted=True), nullable=True
    )


class Bid(Base):
    __tablename__ = "bids"
    __table_args__ = (
        UniqueConstraint("team_id", "request_id", name="uq_bids_team_request"),
        Index("ix_bids_lot_created", "lot_id", "created_at"),
        CheckConstraint("amount_units > 0", name="ck_bids_amount_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    amount_units: Mapped[int] = mapped_column(Integer)
    request_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)


class LotPass(Base):
    __tablename__ = "lot_passes"
    __table_args__ = (PrimaryKeyConstraint("lot_id", "team_id"),)

    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)


class SquadEntry(Base):
    __tablename__ = "squad_entries"
    __table_args__ = (
        UniqueConstraint("lot_id", name="uq_squad_entries_lot"),
        UniqueConstraint("room_id", "cricketer_id", name="uq_squad_entries_room_cricketer"),
        CheckConstraint("price_units > 0", name="ck_squad_entries_price"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    cricketer_id: Mapped[int] = mapped_column(ForeignKey("cricketers.id"))
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id", ondelete="CASCADE"))
    price_units: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(_ts(), default=utcnow)


class Result(Base):
    __tablename__ = "results"
    __table_args__ = (PrimaryKeyConstraint("room_id", "team_id"),)

    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    score: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    rating_total: Mapped[int] = mapped_column(Integer)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eligible: Mapped[bool] = mapped_column(Boolean)


class WsTicket(Base):
    __tablename__ = "ws_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(_ts())
    used_at: Mapped[datetime | None] = mapped_column(_ts(), nullable=True)
