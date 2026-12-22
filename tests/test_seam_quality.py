"""Seam depth and contribution balance (Pokémonteau launch ticket 12).

Fixture phonemes are the real lexicon sequences, and the expected values are the
ones the ticket-05 probe established on real pairs.
"""
from pymanteau.linguistics.splice import (
    contribution_balance,
    generate_candidates,
    seam_depth,
)

CHARMANDER = ("CH", "AA1", "R", "M", "AE0", "N", "D", "ER0")
ARMAROUGE = ("AA1", "R", "M", "ER0", "JH", "OW2")
EEVEE = ("IY1", "V", "IY0")
VAPOREON = ("V", "EY1", "P", "ER0", "IY0", "N")
VOLTORB = ("V", "AO1", "L", "T", "AO2", "R", "T")
TORTERRA = ("T", "AO0", "R", "T", "EH1", "R", "AH0")


def _cut_at(left, right, left_cut):
    """The standard candidate hinged at ``left_cut``."""
    [c] = [c for c in generate_candidates(left, right) if c.left_cut == left_cut]
    return c


class TestSeamDepth:
    def test_probe_fixtures(self):
        assert seam_depth(CHARMANDER, ARMAROUGE, 1) == 3  # AA R M
        assert seam_depth(EEVEE, VAPOREON, 1) == 1  # V only

    def test_ignores_stress(self):
        # voltorb's AO2 vs torterra's AO0 still agree: T AO R T
        assert seam_depth(VOLTORB, TORTERRA, 3) == 4

    def test_stops_at_the_end_of_either_word(self):
        assert seam_depth(("K", "AE1", "T"), ("T", "AE1"), 2) == 1

    def test_candidates_carry_depth_and_balance(self):
        c = _cut_at(CHARMANDER, ARMAROUGE, 1)  # charmarouge
        assert c.seam_depth == 3
        assert c.contribution_balance == contribution_balance(1, len(ARMAROUGE), 3)


class TestContributionBalance:
    def test_even_blend_is_one_half(self):
        # voltorterra: 3 left-only phonemes (V AO L), 3 right-only (EH R AH)
        assert contribution_balance(3, len(TORTERRA), 4) == 0.5

    def test_an_erased_source_scores_low(self):
        # charmarouge keeps only CH of charmander: 1 vs 3
        assert contribution_balance(1, len(ARMAROUGE), 3) == 0.25

    def test_nothing_unique_is_zero_not_a_crash(self):
        assert contribution_balance(0, 1, 1) == 0.0

