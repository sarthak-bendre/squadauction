# Game rules only, no database access here so it's easy to unit test.

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.models import Role

UNITS_PER_CRORE = 4  # 1 unit = 0.25 crore

DEFAULT_ROLE_MINIMUMS: dict[str, int] = {
    Role.BATTER: 3,
    Role.BOWLER: 3,
    Role.WICKETKEEPER: 1,
    Role.ALL_ROUNDER: 1,
}

ROLE_BONUS = Decimal(5)
MAX_OVERSEAS = 4

# Pool size per team: 13 players, so there is some choice beyond the 11 needed.
POOL_PER_TEAM: dict[str, int] = {
    Role.WICKETKEEPER: 2,
    Role.ALL_ROUNDER: 3,
    Role.BATTER: 4,
    Role.BOWLER: 4,
}


def default_settings(max_players: int = 8) -> dict:
    return {
        "max_players": max_players,
        "budget_units": 100 * UNITS_PER_CRORE,
        "squad_size": 11,
        "lot_seconds": 20,
        "extension_seconds": 15,
        "max_lot_seconds": 300,
        "min_increment_units": 1,
        "reserve_price_units": 4,  # lowest base price in the catalogue (1 crore)
        "role_minimums": dict(DEFAULT_ROLE_MINIMUMS),
        "reoffer_unsold": True,
        "max_overseas": MAX_OVERSEAS,
    }


def overseas_limit(settings: Mapping) -> int:
    # rooms created before the cap existed have no setting, they get the default
    return settings.get("max_overseas", MAX_OVERSEAS)


def units_to_crore(units: int) -> str:
    return f"{Decimal(units) / UNITS_PER_CRORE:.2f}"


def roles_still_needed(counts: Mapping[str, int], minimums: Mapping[str, int]) -> int:
    return sum(max(0, need - counts.get(role, 0)) for role, need in minimums.items())


def can_add_role(counts: Mapping[str, int], role: str, squad_size: int, minimums: Mapping[str, int]) -> bool:
    """True if the squad has a free slot and adding `role` still leaves room for every role minimum."""
    size = sum(counts.values())
    if size >= squad_size:
        return False
    after = Counter(counts)
    after[role] += 1
    return roles_still_needed(after, minimums) <= squad_size - (size + 1)


def max_affordable_bid(budget_units: int, squad_count: int, squad_size: int, reserve_units: int) -> int:
    """Largest bid that still leaves `reserve_units` for every slot left after this purchase."""
    slots_after = max(0, squad_size - squad_count - 1)
    return budget_units - reserve_units * slots_after


def minimum_next_bid(base_price_units: int, current_units: int | None, increment_units: int) -> int:
    return base_price_units if current_units is None else current_units + increment_units


@dataclass(frozen=True)
class PoolCandidate:
    id: int
    role: str
    overseas: bool = False


def build_pool(candidates: Sequence[PoolCandidate], team_count: int, seed: int) -> list[int]:
    """Pick a role-balanced, shuffled list of cricketer ids for a room."""
    # About a third of each role can be overseas, so every team can fill its squad under the cap.
    rng = random.Random(seed)
    chosen: list[int] = []
    for role, per_team in POOL_PER_TEAM.items():
        local = sorted(c.id for c in candidates if c.role == role and not c.overseas)
        foreign = sorted(c.id for c in candidates if c.role == role and c.overseas)
        rng.shuffle(local)
        rng.shuffle(foreign)
        want = per_team * team_count
        n_foreign = min(len(foreign), want // 3)
        n_local = min(len(local), want - n_foreign)
        n_foreign = min(len(foreign), want - n_local)  # top up with overseas if short on locals
        chosen.extend(local[:n_local] + foreign[:n_foreign])
    rng.shuffle(chosen)
    return chosen


def pool_is_viable(
    role_counts: Mapping[str, int],
    team_count: int,
    squad_size: int,
    minimums: Mapping[str, int],
    *,
    overseas: int = 0,
    max_overseas: int = MAX_OVERSEAS,
) -> bool:
    total = sum(role_counts.values())
    if total < squad_size * team_count:
        return False
    if total - overseas < (squad_size - max_overseas) * team_count:
        return False
    return all(role_counts.get(role, 0) >= need * team_count for role, need in minimums.items())


@dataclass(frozen=True)
class TeamSquad:
    team_id: int
    budget_units: int
    roles: tuple[str, ...]
    ratings: tuple[int, ...]


@dataclass(frozen=True)
class TeamScore:
    team_id: int
    rating_total: int
    score: Decimal
    complete: bool
    roles_satisfied: bool
    eligible: bool
    rank: int | None


def score_squad(squad: TeamSquad, squad_size: int, minimums: Mapping[str, int]) -> tuple[int, Decimal, bool, bool]:
    total = sum(squad.ratings)
    roles_ok = roles_still_needed(Counter(squad.roles), minimums) == 0
    complete = len(squad.ratings) >= squad_size
    score = Decimal(total) / Decimal(squad_size) + (ROLE_BONUS if roles_ok else Decimal(0))
    return total, score.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), complete, roles_ok


def rank_teams(squads: Iterable[TeamSquad], squad_size: int, minimums: Mapping[str, int]) -> list[TeamScore]:
    # Only full squads that meet the role minimums get a rank. Ties are broken on money left,
    # and teams level on both share the rank.
    scored = []
    for sq in squads:
        total, score, complete, roles_ok = score_squad(sq, squad_size, minimums)
        scored.append((sq, total, score, complete, roles_ok))

    eligible = [s for s in scored if s[3] and s[4]]
    eligible.sort(key=lambda s: (-s[1], -s[0].budget_units))
    ranks: dict[int, int] = {}
    prev_key = None
    for position, s in enumerate(eligible, start=1):
        key = (s[1], s[0].budget_units)
        if key != prev_key:
            current_rank = position
            prev_key = key
        ranks[s[0].team_id] = current_rank

    out = [
        TeamScore(
            team_id=sq.team_id,
            rating_total=total,
            score=score,
            complete=complete,
            roles_satisfied=roles_ok,
            eligible=complete and roles_ok,
            rank=ranks.get(sq.team_id),
        )
        for sq, total, score, complete, roles_ok in scored
    ]
    out.sort(key=lambda t: (t.rank is None, t.rank or 0, -t.score, -t.rating_total))
    return out
