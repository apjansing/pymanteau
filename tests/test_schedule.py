"""Day selection (ported from Pokémonteau's issue #07, depth-floor and depth-quota tests).

Covers band assignment, the cooldown and its boundaries, determinism, the
splice-type fallback, the depth floor and quotas as per-site settings, and the
date-hash target for corpora without seed profiles.
"""
from dataclasses import replace
from datetime import date, timedelta

import pytest

from pymanteau.puzzles.levers import Levers
from pymanteau.puzzles.schedule import (
    Candidate,
    DepthQuota,
    ScheduleSettings,
    SeedProfile,
    TreatRule,
    band_for_weekday,
    cooldown_blocked,
    date_for_number,
    hash_targets,
    last_of_next_month,
    nearest_candidate,
    puzzle_number,
    required_depth,
    seed_for_band,
    select_for_dates,
)

MONDAY = date(2026, 6, 15)  # a real Monday
WEEK = [MONDAY + timedelta(days=i) for i in range(7)]
FLAT = SeedProfile(Levers(0.5, 0.5, 0.5, 0.5))
SEVEN_BANDS = ScheduleSettings(n_bands=7)


def _cand(pool_id, left, right, band, levers, *, splice_type="standard", served=False, depth=1):
    return Candidate(
        pool_id=pool_id,
        left_source=left,
        right_source=right,
        splice_point="X",
        canonical_spelling=f"{left}{right}",
        splice_type=splice_type,
        band=band,
        levers=Levers(*levers),
        served=served,
        seam_depth=depth,
    )


def _flat_profiles(pool):
    return {n: FLAT for c in pool for n in (c.left_source, c.right_source)}


class TestBandForWeekday:
    def test_monday_is_lowest_sunday_is_highest(self):
        assert [band_for_weekday(d, 7) for d in WEEK] == [0, 1, 2, 3, 4, 5, 6]

    def test_fewer_bands_clamp_the_tail_weekdays(self):
        assert [band_for_weekday(d, 5) for d in WEEK] == [0, 1, 2, 3, 4, 4, 4]

    def test_one_band_is_every_day(self):
        assert {band_for_weekday(d, 1) for d in WEEK} == {0}


class TestSeedForBand:
    def test_pick_is_deterministic_and_a_member(self):
        pop = ["abra", "bulbasaur", "charmander", "eevee"]
        assert seed_for_band(MONDAY, pop) == seed_for_band(MONDAY, pop)
        assert seed_for_band(MONDAY, pop) in pop

    def test_empty_population_yields_no_seed(self):
        assert seed_for_band(MONDAY, []) is None


class TestHashTargets:
    def test_deterministic_in_unit_interval_and_varies_by_day(self):
        assert hash_targets(MONDAY) == hash_targets(MONDAY)
        assert all(0.0 <= v <= 1.0 for v in hash_targets(MONDAY).as_vector())
        assert hash_targets(MONDAY) != hash_targets(MONDAY + timedelta(days=1))


class TestCooldownBoundaries:
    def test_within_window_is_blocked_and_n_plus_5_is_eligible(self):
        usage = {"eevee": [MONDAY]}
        for offset in range(1, 5):
            assert cooldown_blocked("eevee", MONDAY + timedelta(days=offset), usage, 4)
        assert not cooldown_blocked("eevee", MONDAY + timedelta(days=5), usage, 4)

    def test_same_day_and_unrelated_entries_are_not_blocked(self):
        usage = {"eevee": [MONDAY]}
        assert not cooldown_blocked("eevee", MONDAY, usage, 4)
        assert not cooldown_blocked("pikachu", MONDAY + timedelta(days=1), usage, 4)

    def test_cooldown_length_is_a_setting(self):
        usage = {"eevee": [MONDAY]}
        assert not cooldown_blocked("eevee", MONDAY + timedelta(days=2), usage, 1)


class TestNearestCandidate:
    def test_picks_closest_levers(self):
        far = _cand(1, "a", "b", 0, (0.9, 0.9, 0.9, 0.9))
        near = _cand(2, "c", "d", 0, (0.5, 0.5, 0.5, 0.5))
        assert nearest_candidate([far, near], Levers(0.5, 0.5, 0.5, 0.5)) is near

    def test_ties_break_on_pool_id_not_load_order(self):
        a = _cand(7, "a", "b", 0, (0.5, 0.5, 0.5, 0.5))
        b = _cand(3, "c", "d", 0, (0.5, 0.5, 0.5, 0.5))
        target = Levers(0.5, 0.5, 0.5, 0.5)
        assert nearest_candidate([a, b], target) is b
        assert nearest_candidate([b, a], target) is b


class TestSelectWeek:
    def _two_per_band_pool(self):
        pool, pid = [], 0
        for band in range(7):
            for k in range(2):
                pid += 1
                name = f"p{band}_{k}"
                pool.append(_cand(pid, name, f"{name}x", band, (0.5, 0.5, 0.5, 0.5)))
        return pool

    def test_fills_seven_days_from_each_weekdays_band(self):
        pool = self._two_per_band_pool()
        sel = select_for_dates(WEEK, pool, _flat_profiles(pool), settings=SEVEN_BANDS)
        assert [s.puzzle_date for s in sel] == WEEK
        assert all(s.candidate.band == d.weekday() for s, d in zip(sel, WEEK))

    def test_is_reproducible(self):
        pool = self._two_per_band_pool()
        first = select_for_dates(WEEK, pool, _flat_profiles(pool), settings=SEVEN_BANDS)
        second = select_for_dates(WEEK, pool, _flat_profiles(pool), settings=SEVEN_BANDS)
        assert [(s.candidate.pool_id, s.seed) for s in first] == [
            (s.candidate.pool_id, s.seed) for s in second
        ]

    def test_enforces_cooldown_within_the_week(self):
        pool = [
            _cand(1, "shared", "mon", 0, (0.5, 0.5, 0.5, 0.5)),
            _cand(2, "shared", "tue", 1, (0.5, 0.5, 0.5, 0.5)),
        ]
        sel = select_for_dates(WEEK[:2], pool, _flat_profiles(pool), settings=SEVEN_BANDS)
        assert [s.candidate.pool_id for s in sel] == [1]

    def test_prior_tail_blocks_a_pick(self):
        pool = [
            _cand(1, "shared", "mon", 0, (0.5, 0.5, 0.5, 0.5)),
            _cand(2, "other", "mon2", 0, (0.9, 0.9, 0.9, 0.9)),
        ]
        sel = select_for_dates(
            [MONDAY], pool, _flat_profiles(pool), settings=SEVEN_BANDS,
            prior_usage={"shared": [MONDAY - timedelta(days=1)]},
        )
        assert [s.candidate.pool_id for s in sel] == [2]

    def test_never_reserves_a_served_candidate(self):
        pool = [
            _cand(1, "a", "b", 0, (0.5, 0.5, 0.5, 0.5), served=True),
            _cand(2, "c", "d", 0, (0.9, 0.9, 0.9, 0.9)),
        ]
        sel = select_for_dates([MONDAY], pool, _flat_profiles(pool))
        assert [s.candidate.pool_id for s in sel] == [2]

    def test_splice_type_falls_back_when_requested_type_is_absent(self):
        internal = SeedProfile(Levers(0.5, 0.5, 0.5, 0.5), "internal")
        pool = [_cand(1, "a", "b", 0, (0.5, 0.5, 0.5, 0.5))]
        [sel] = select_for_dates([MONDAY], pool, {"a": internal, "b": internal})
        assert (sel.splice_type_requested, sel.splice_type_fallback) == ("internal", True)


class TestWithoutProfiles:
    def test_targets_come_from_the_date_hash(self):
        pool = [_cand(i, f"l{i}", f"r{i}", 0, (i / 10,) * 4) for i in range(11)]
        [sel] = select_for_dates([MONDAY], pool)
        assert sel.seed is None
        assert sel.candidate is nearest_candidate(pool, hash_targets(MONDAY))

    def test_fills_a_month_with_distinct_puzzles(self):
        pool = [_cand(i, f"l{i}", f"r{i}", 0, (i / 100,) * 4) for i in range(100)]
        days = [MONDAY + timedelta(days=i) for i in range(30)]
        sel = select_for_dates(days, pool)
        assert len(sel) == 30 and len({s.candidate.pool_id for s in sel}) == 30


# --- Depth floor (Pokémonteau ADR-0021) and quotas (ADR-0017) ----------------------


def _depth_pool(depth_counts):
    """Depth-1 candidates sit on the target; deeper ones far from it, so any deep
    pick is the floor's or the quota's doing."""
    out, pid = [], 0
    for depth, n in depth_counts.items():
        near = 0.5 if depth == 1 else 0.0
        for _ in range(n):
            pid += 1
            out.append(_cand(pid, f"l{pid}", f"r{pid}", 0, (near,) * 4, depth=depth))
    return out


def _fill(pool, days, settings, prior_depths=None):
    dates = [MONDAY + timedelta(days=i) for i in range(days)]
    sel = select_for_dates(dates, pool, _flat_profiles(pool), settings=settings, prior_depths=prior_depths)
    return {s.puzzle_date: s for s in sel}


FLOOR_2 = ScheduleSettings(depth_floor=2)
# A large corpus's rules: floor 2, a depth-2 seam at least every 3 days, depth 3
# weekly, depth-4+ treats at most monthly, seven difficulty bands.
DEEP = ScheduleSettings(
    depth_floor=2,
    quotas=(DepthQuota(2, 3), DepthQuota(3, 7)),
    treat=TreatRule(4, 28),
    cooldown_days=4,
    n_bands=7,
)
QUOTAS_ONLY = replace(DEEP, depth_floor=1, n_bands=1)


class TestDepthFloor:
    def test_no_day_is_shallower_than_the_floor_while_supply_lasts(self):
        days = _fill(_depth_pool({1: 200, 2: 60, 3: 10}), 42, FLOOR_2)
        assert len(days) == 42
        assert all(s.candidate.seam_depth >= 2 for s in days.values())

    def test_running_out_falls_back_instead_of_leaving_days_empty(self):
        days = _fill(_depth_pool({1: 60, 2: 5}), 14, FLOOR_2)
        assert len(days) == 14
        shallow = [s for s in days.values() if s.candidate.seam_depth < 2]
        assert len(shallow) == 9 and all(s.depth_fallback for s in shallow)

    def test_floor_one_lets_the_target_decide(self):
        days = _fill(_depth_pool({1: 200, 2: 40}), 42, ScheduleSettings())
        assert all(s.candidate.seam_depth == 1 for s in days.values())


class TestDepthQuotas:
    def _windows(self, days):
        depths = [days[d].candidate.seam_depth for d in sorted(days)]
        return [depths[i : i + 7] for i in range(len(depths) - 6)]

    def test_every_week_gets_two_deep_and_one_deeper_seam(self):
        days = _fill(_depth_pool({1: 200, 2: 40, 3: 20}), 42, QUOTAS_ONLY)
        assert len(days) == 42
        for window in self._windows(days):
            assert sum(d >= 2 for d in window) >= 2
            assert sum(d >= 3 for d in window) >= 1

    def test_most_days_stay_ordinary(self):
        days = _fill(_depth_pool({1: 200, 2: 40, 3: 20}), 42, QUOTAS_ONLY)
        assert sum(s.candidate.seam_depth >= 2 for s in days.values()) <= 21

    def test_treats_are_never_forced_more_than_once_per_spacing(self):
        days = _fill(_depth_pool({1: 200, 4: 20}), 28, QUOTAS_ONLY)
        assert sum(s.candidate.seam_depth >= 4 for s in days.values()) == 1
        assert len(days) == 28

    def test_already_scheduled_days_count_toward_the_quota(self):
        prior = {MONDAY - timedelta(days=1): 3, MONDAY - timedelta(days=2): 2}
        days = _fill(_depth_pool({1: 50, 2: 10, 3: 10}), 1, QUOTAS_ONLY, prior_depths=prior)
        assert days[MONDAY].candidate.seam_depth == 1

    def test_quotas_are_per_site(self):
        # A small corpus: one depth-3 seam a month instead of a week.
        monthly = ScheduleSettings(quotas=(DepthQuota(3, 30),))
        days = _fill(_depth_pool({1: 200, 3: 10}), 28, monthly)
        assert sum(s.candidate.seam_depth >= 3 for s in days.values()) == 1

    def test_deepest_owed_quota_wins(self):
        quotas = (DepthQuota(2, 3), DepthQuota(3, 7))
        assert required_depth(MONDAY, {}, quotas) == 3
        assert required_depth(MONDAY, {MONDAY - timedelta(days=1): 3}, quotas) == 1

    def test_lookback_covers_the_longest_rule(self):
        assert DEEP.lookback_days == 28
        assert ScheduleSettings().lookback_days == 0
        assert ScheduleSettings(treat=TreatRule(4, 60)).lookback_days == 60


class TestCalendar:
    def test_puzzle_numbers_roundtrip_from_the_epoch(self):
        epoch = date(2026, 5, 1)
        assert puzzle_number(epoch, epoch) == 1
        assert date_for_number(42, epoch) == epoch + timedelta(days=41)

    @pytest.mark.parametrize(
        "today, horizon",
        [
            (date(2026, 6, 20), date(2026, 7, 31)),
            (date(2026, 1, 1), date(2026, 2, 28)),
            (date(2026, 12, 5), date(2027, 1, 31)),
        ],
    )
    def test_last_of_next_month(self, today, horizon):
        assert last_of_next_month(today) == horizon
