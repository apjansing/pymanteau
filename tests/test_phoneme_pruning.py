"""Tests for the pure phoneme-pruning logic behind Pokémonteau ADR-0002.

These cover stress-collapsing, leading-phoneme extraction, phoneme containment,
and the viable-right-source predicate — all without g2p, so the
candidate-pruning rule can be verified in isolation.
"""

from pymanteau.linguistics.phoneme_pruning import (
    collapse_stress,
    is_viable_right_source,
    leading_phoneme,
    phoneme_containment,
)

# Phoneme sequences (stress-bearing ARPAbet, as g2p emits them).
# Eevee / Vaporeon come straight from CONTEXT.md's worked example.
EEVEE = ["IY1", "V", "IY0"]
VAPOREON = ["V", "EY1", "P", "ER0", "IY0", "N"]
# Bulbasaur has an S mid-name; Squirtle leads with S; Pikachu has neither B nor S.
BULBASAUR = ["B", "AH1", "L", "B", "AH0", "S", "AO0", "R"]
SQUIRTLE = ["S", "K", "W", "ER1", "T", "AH0", "L"]
PIKACHU = ["P", "IY1", "K", "AA1", "CH", "UW0"]


class TestCollapseStress:
    def test_strips_vowel_stress_digits(self):
        assert collapse_stress("IY1") == "IY"
        assert collapse_stress("ER0") == "ER"
        assert collapse_stress("AW2") == "AW"

    def test_leaves_consonants_untouched(self):
        assert collapse_stress("V") == "V"
        assert collapse_stress("NG") == "NG"
        assert collapse_stress("CH") == "CH"

    def test_already_collapsed_is_idempotent(self):
        assert collapse_stress("AH") == "AH"

    def test_blank_is_blank(self):
        assert collapse_stress("") == ""
        assert collapse_stress("  ") == ""


class TestLeadingPhoneme:
    def test_collapses_leading_vowel(self):
        assert leading_phoneme(EEVEE) == "IY"

    def test_leading_consonant(self):
        assert leading_phoneme(VAPOREON) == "V"

    def test_empty_sequence_is_none(self):
        assert leading_phoneme([]) is None

    def test_skips_blank_tokens(self):
        assert leading_phoneme(["", "  ", "V", "AH0"]) == "V"


class TestPhonemeContainment:
    def test_distinct_collapsed_in_first_seen_order(self):
        # IY1, V, IY0 -> IY, V (IY0 collapses onto the already-seen IY)
        assert phoneme_containment(EEVEE) == ["IY", "V"]

    def test_full_sequence(self):
        assert phoneme_containment(VAPOREON) == ["V", "EY", "P", "ER", "IY", "N"]

    def test_filters_blanks(self):
        assert phoneme_containment(["", " ", "V", "V"]) == ["V"]


class TestViableRightSource:
    def test_evaporeon_eevee_plus_vaporeon(self):
        # Vaporeon leads with V; Eevee contains V -> viable (yields "Evaporeon").
        assert is_viable_right_source(EEVEE, VAPOREON) is True

    def test_bulbasaur_contains_s_so_squirtle_is_viable(self):
        # Squirtle leads with S; Bulbasaur contains S. (AC case)
        assert is_viable_right_source(BULBASAUR, SQUIRTLE) is True

    def test_pikachu_lacks_b_so_bulbasaur_is_not_viable(self):
        # Bulbasaur leads with B; Pikachu has no B. (AC case)
        assert is_viable_right_source(PIKACHU, BULBASAUR) is False

    def test_splice_is_one_way_squirtle_plus_bulbasaur_fails(self):
        # CONTEXT: Squirtle + Bulbasaur is no valid splice — B isn't in Squirtle.
        assert is_viable_right_source(SQUIRTLE, BULBASAUR) is False

    def test_vowel_match_collapses_across_stress(self):
        # left contains IY0, right leads with IY1 -> the same phoneme once collapsed.
        assert is_viable_right_source(["IY0", "N"], ["IY1", "T"]) is True

    def test_empty_right_is_not_viable(self):
        assert is_viable_right_source(BULBASAUR, []) is False
