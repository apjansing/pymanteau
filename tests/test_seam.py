"""Tests for chain seam scoring.

The seam score rates how plausible a candidate manteau sounds at its splice
point, using the phoneme chain's transition weights. These tests use a
small fixed chain fixture so the scoring is verified in isolation.
"""

import pytest

from pymanteau.linguistics.seam import SeamScorer, seam_bigram
from pymanteau.linguistics.splice import generate_candidates

EEVEE = ["IY1", "V", "IY0"]
VAPOREON = ["V", "EY1", "P", "ER0", "IY0", "N"]

# A tiny fixed chain: a couple of common transitions and a couple of rare ones.
FIXTURE_WEIGHTS = {
    ("V", "EY1"): 0.25,  # the Evaporeon seam — plausible
    ("V", "ZH"): 0.0008,  # contrived rare alternative seam
    ("AE1", "S"): 0.31,
    ("AE1", "ZH"): 0.0005,
}


@pytest.fixture
def scorer():
    return SeamScorer(FIXTURE_WEIGHTS)


class TestSeamBigram:
    def test_bigram_straddles_the_splice_index(self):
        # splice_index points at the hinge phoneme; the seam is hinge -> next.
        assert seam_bigram(["IY1", "V", "EY1", "P"], 1) == ("V", "EY1")

    def test_filters_blank_tokens_before_indexing(self):
        assert seam_bigram(["IY1", "", "V", "EY1"], 1) == ("V", "EY1")


class TestSeamScore:
    def test_returns_transition_weight_at_seam(self, scorer):
        assert scorer.score(["IY1", "V", "EY1", "P"], 1) == 0.25

    def test_high_probability_seam_scores_strictly_higher(self, scorer):
        plausible = scorer.score(["IY1", "V", "EY1"], 1)  # V -> EY1 (0.25)
        implausible = scorer.score(["IY1", "V", "ZH"], 1)  # V -> ZH (0.0008)
        assert plausible > implausible

    def test_unobserved_transition_scores_zero(self, scorer):
        assert scorer.score(["AE1", "B", "K"], 1) == 0.0

    def test_score_is_deterministic(self, scorer):
        seq = ["IY1", "V", "EY1"]
        assert scorer.score(seq, 1) == scorer.score(seq, 1) == 0.25

    def test_seam_with_no_following_phoneme_scores_zero(self, scorer):
        assert scorer.score(["IY1", "V"], 1) == 0.0  # nothing after the hinge
        assert scorer.score(["IY1", "V"], 5) == 0.0  # index out of range

    def test_score_in_unit_interval(self, scorer):
        # Transition weights are normalized probabilities in [0, 1].
        for seq, idx in [(["IY1", "V", "EY1"], 1), (["AE1", "S", "T"], 0)]:
            s = scorer.score(seq, idx)
            assert 0.0 <= s <= 1.0


class TestScoreCandidate:
    def test_scores_the_candidate_at_its_left_cut(self, scorer):
        # Evaporeon candidate: left_cut == 1, seam V -> EY1.
        c = generate_candidates(EEVEE, VAPOREON)[0]
        assert c.left_cut == 1
        assert scorer.score_candidate(c) == 0.25
