from collections import Counter
from decimal import Decimal

from app.auction import rules
from app.models import Role

MIN = rules.DEFAULT_ROLE_MINIMUMS
B, W, K, A = Role.BATTER, Role.BOWLER, Role.WICKETKEEPER, Role.ALL_ROUNDER
BALANCED = (B, B, B, W, W, W, K, A, B, W, A)


def squad(team_id: int, total: int, *, budget: int = 0, roles=BALANCED) -> rules.TeamSquad:
    n = len(roles)
    ratings = [total // n] * n
    ratings[0] += total - sum(ratings)
    return rules.TeamSquad(team_id=team_id, budget_units=budget, roles=tuple(roles), ratings=tuple(ratings))


def test_scoring_example():
    _, score, complete, roles_ok = rules.score_squad(squad(1, 946), 11, MIN)
    assert (score, complete, roles_ok) == (Decimal("91.00"), True, True)
    assert rules.score_squad(squad(2, 935), 11, MIN)[1] == Decimal("90.00")


def test_incomplete_squad_scores_empty_slots_as_zero_and_is_unranked():
    partial = squad(1, 800, roles=BALANCED[:9])  # 9 players, all role minima met
    ranked = rules.rank_teams([partial, squad(2, 700)], 11, MIN)
    by_id = {t.team_id: t for t in ranked}
    assert by_id[1].score == (Decimal(800) / 11 + 5).quantize(Decimal("0.01"))
    assert by_id[1].eligible is False and by_id[1].rank is None
    assert by_id[2].rank == 1


def test_missing_role_minimum_disqualifies():
    no_keeper = (B, B, B, W, W, W, A, B, W, A, B)
    ranked = rules.rank_teams([squad(1, 990, roles=no_keeper)], 11, MIN)
    assert ranked[0].roles_satisfied is False and ranked[0].eligible is False
    assert ranked[0].score == Decimal("90.00")  # no +5 bonus


def test_ties_break_on_remaining_budget_then_share_rank():
    ranked = rules.rank_teams(
        [squad(1, 900, budget=10), squad(2, 900, budget=30), squad(3, 900, budget=10), squad(4, 950)], 11, MIN
    )
    assert [(t.team_id, t.rank) for t in ranked] == [(4, 1), (2, 2), (1, 3), (3, 3)]


def test_no_qualifying_team_gives_practice_result():
    ranked = rules.rank_teams([squad(1, 500, roles=BALANCED[:5])], 11, MIN)
    assert all(t.rank is None for t in ranked)


def test_budget_reserve_for_remaining_slots():
    # Empty squad, 100 crore: must keep 1 crore (4 units) for each of the other 10 slots.
    assert rules.max_affordable_bid(400, 0, 11, 4) == 360
    assert rules.max_affordable_bid(40, 10, 11, 4) == 40  # last slot: the whole budget


def test_role_feasibility_blocks_flex_slots_needed_for_minimums():
    nine_batters_and_a_keeper = Counter({B: 9, K: 1})
    # 1 slot left but bowlers (3) and an all-rounder (1) are still missing: nothing fits.
    assert not rules.can_add_role(nine_batters_and_a_keeper, W, 11, MIN)
    counts = Counter({B: 3, W: 3, K: 1})  # 7 players, needs one all-rounder, 4 slots free
    assert rules.can_add_role(counts, B, 11, MIN)
    assert rules.can_add_role(counts, A, 11, MIN)
    assert not rules.can_add_role(Counter({B: 11}), A, 11, MIN)


def test_minimum_next_bid():
    assert rules.minimum_next_bid(8, None, 1) == 8  # first bid may equal base price
    assert rules.minimum_next_bid(8, 9, 1) == 10


def test_pool_is_role_balanced_and_large_enough():
    candidates = [rules.PoolCandidate(i, role) for i, role in enumerate([K] * 20 + [A] * 28 + [B] * 36 + [W] * 36)]
    role_of = {c.id: c.role for c in candidates}
    for teams in range(2, 9):
        pool = rules.build_pool(candidates, teams, seed=teams)
        assert len(pool) == len(set(pool)) >= 11 * teams
        assert rules.pool_is_viable(Counter(role_of[i] for i in pool), teams, 11, MIN)


def test_pool_keeps_overseas_to_about_a_third():
    roles = [K] * 24 + [A] * 46 + [B] * 49 + [W] * 75
    candidates = [rules.PoolCandidate(i, role, overseas=i % 3 == 0) for i, role in enumerate(roles)]
    by_id = {c.id: c for c in candidates}
    for teams in range(2, 9):
        pool = rules.build_pool(candidates, teams, seed=teams)
        overseas = sum(by_id[i].overseas for i in pool)
        assert overseas <= len(pool) // 3
        assert rules.pool_is_viable(Counter(by_id[i].role for i in pool), teams, 11, MIN, overseas=overseas)


def test_pool_without_enough_locals_is_not_viable():
    counts = Counter({K: 4, A: 6, B: 8, W: 8})
    assert rules.pool_is_viable(counts, 2, 11, MIN, overseas=4)
    assert not rules.pool_is_viable(counts, 2, 11, MIN, overseas=13)
