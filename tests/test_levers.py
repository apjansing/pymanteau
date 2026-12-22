"""Tests for the four continuous difficulty levers (Pokémonteau ADR-0005 / ADR-0011).

Pure logic: per-candidate raw lever features, pool-relative [0,1] normalization,
per-slot vector normalization, and lever distance.
"""

import pytest

from pymanteau.puzzles.levers import (
    LEVER_NAMES,
    LeverBounds,
    Levers,
    compute_features,
    lever_distance,
    normalize_levers,
    normalize_vectors,
)

EEVEE = ["IY1", "V", "IY0"]
VAPOREON = ["V", "EY1", "P", "ER0", "IY0", "N"]
BULBASAUR = ["B", "AH0", "L", "B", "AE1", "S", "UW0", "ER0"]
SQUIRTLE = ["S", "K", "W", "ER1", "T", "AH0", "L"]


class TestConstants:
    def test_lever_names(self):
        assert LEVER_NAMES == (
            "obscurity",
            "cleverness",
            "reveal_economy_tightness",
            "overlap_length",
        )


class TestComputeFeatures:
    def test_overlap_is_shared_containment_count(self):
        # containment(eevee)={IY,V}, containment(vaporeon)={V,EY,P,ER,IY,N} -> {IY,V}=2
        f = compute_features(
            left_phonemes=EEVEE,
            right_phonemes=VAPOREON,
            contribution_balance=0.0084,
            avg_order=133.5,
            fact_count=9,
        )
        assert f.overlap_length == 2.0
        assert f.cleverness == 0.0084
        assert f.obscurity == 133.5
        assert f.reveal_economy == 9.0

    def test_overlap_bulbasaur_squirtle(self):
        # {B,AH,L,AE,S,UW,ER} ∩ {S,K,W,ER,T,AH,L} = {AH,L,S,ER} = 4
        f = compute_features(
            left_phonemes=BULBASAUR,
            right_phonemes=SQUIRTLE,
            contribution_balance=0.03,
            avg_order=10.0,
            fact_count=8,
        )
        assert f.overlap_length == 4.0


class TestNormalize:
    def _bounds(self):
        return LeverBounds(
            obscurity=(1.0, 1000.0),
            cleverness=(0.0, 0.3),
            reveal_economy=(4.0, 16.0),
            overlap_length=(0.0, 8.0),
        )

    def test_minmax_scales_into_unit_interval(self):
        f = compute_features(
            left_phonemes=EEVEE,
            right_phonemes=VAPOREON,
            contribution_balance=0.15,
            avg_order=500.5,
            fact_count=10,
        )
        lv = normalize_levers(f, self._bounds())
        for v in lv.as_vector():
            assert 0.0 <= v <= 1.0
        assert lv.cleverness == pytest.approx(0.5)  # 0.15 of [0,0.3]

    def test_reveal_economy_tightness_is_inverted(self):
        # More exposed fields -> looser economy -> LOWER tightness.
        loose = normalize_levers(
            compute_features(
                left_phonemes=EEVEE,
                right_phonemes=VAPOREON,
                contribution_balance=0.0,
                avg_order=1.0,
                fact_count=16,
            ),
            self._bounds(),
        )
        tight = normalize_levers(
            compute_features(
                left_phonemes=EEVEE,
                right_phonemes=VAPOREON,
                contribution_balance=0.0,
                avg_order=1.0,
                fact_count=4,
            ),
            self._bounds(),
        )
        assert loose.reveal_economy_tightness == pytest.approx(0.0)
        assert tight.reveal_economy_tightness == pytest.approx(1.0)

    def test_values_clamp_outside_bounds(self):
        f = compute_features(
            left_phonemes=EEVEE,
            right_phonemes=VAPOREON,
            contribution_balance=0.9,
            avg_order=5000.0,
            fact_count=0,
        )
        lv = normalize_levers(f, self._bounds())
        assert lv.obscurity == 1.0  # 5000 clamps to 1
        assert lv.cleverness == 1.0  # 0.9 clamps to 1
        assert lv.reveal_economy_tightness == 1.0  # 0 fields -> fully tight

    def test_degenerate_bounds_are_neutral(self):
        bounds = LeverBounds((5.0, 5.0), (0.0, 0.0), (8.0, 8.0), (2.0, 2.0))
        f = compute_features(
            left_phonemes=EEVEE,
            right_phonemes=VAPOREON,
            contribution_balance=0.0,
            avg_order=5.0,
            fact_count=8,
        )
        lv = normalize_levers(f, bounds)
        assert lv.obscurity == 0.5 and lv.cleverness == 0.5 and lv.overlap_length == 0.5


class TestLeverDistance:
    def test_zero_distance_to_self(self):
        lv = Levers(0.2, 0.4, 0.6, 0.8)
        assert lever_distance(lv, lv) == 0.0

    def test_euclidean_over_lever_vector(self):
        a = Levers(0.0, 0.0, 0.0, 0.0)
        b = Levers(0.0, 0.0, 0.0, 1.0)
        assert lever_distance(a, b) == pytest.approx(1.0)

    def test_as_vector_order_matches_lever_names(self):
        lv = Levers(
            obscurity=0.1,
            cleverness=0.2,
            reveal_economy_tightness=0.3,
            overlap_length=0.4,
        )
        assert lv.as_vector() == (0.1, 0.2, 0.3, 0.4)

    def test_from_mapping_fills_missing_levers_with_zero(self):
        assert Levers.from_mapping({"cleverness": 0.7}) == Levers(0.0, 0.7, 0.0, 0.0)


class TestNormalizeVectors:
    def test_each_slot_scales_against_its_own_range(self):
        out = normalize_vectors(
            {"a": {"x": 0, "y": 10}, "b": {"x": 5, "y": 10}, "c": {"x": 10, "y": 10}},
            ("x", "y"),
        )
        assert [out[n]["x"] for n in "abc"] == [0.0, 0.5, 1.0]
        assert {out[n]["y"] for n in "abc"} == {0.5}  # degenerate slot is neutral

    def test_missing_value_is_neutral(self):
        assert normalize_vectors({"a": {"x": 1}, "b": {}}, ("x",))["b"]["x"] == 0.5
