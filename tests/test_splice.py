"""Tests for the standard/internal phoneme splice engine (Pokémonteau ADR-0001).

Phoneme-level behaviour only — canonical spelling is exercised separately.
Sequences are stress-bearing ARPAbet, as g2p emits and as HAS_PHONEME_PART stores.
"""

from pymanteau.linguistics.splice import (
    SpliceCandidate,
    align,
    canonical_spelling,
    generate_candidates,
    is_degenerate,
    sanitize,
)

# From CONTEXT.md's worked example.
EEVEE = ["IY1", "V", "IY0"]
VAPOREON = ["V", "EY1", "P", "ER0", "IY0", "N"]
# From the live graph.
BULBASAUR = ["B", "AH0", "L", "B", "AE1", "S", "UW0", "ER0"]
SQUIRTLE = ["S", "K", "W", "ER1", "T", "AH0", "L"]
# Degenerate suffix-containment example: Mewtwo contains Two as a suffix.
MEWTWO = ["M", "Y", "UW1", "T", "UW2"]
TWO = ["T", "UW1"]


class TestStandardSplice:
    def test_evaporeon_phoneme_sequence(self):
        cands = generate_candidates(EEVEE, VAPOREON)
        assert len(cands) == 1
        c = cands[0]
        assert list(c.phonemes) == ["IY1", "V", "EY1", "P", "ER0", "IY0", "N"]
        assert c.splice_point == "V"  # Vaporeon's leading phoneme, the hinge
        assert c.left_cut == 1  # Eevee trimmed past its internal V (position 1)
        assert c.right_start == 1  # Vaporeon kept intact minus its overlapped lead
        assert c.internal is False

    def test_right_source_kept_intact_minus_overlap(self):
        # Everything after the right source's leading phoneme survives verbatim.
        c = generate_candidates(EEVEE, VAPOREON)[0]
        assert list(c.phonemes)[-5:] == VAPOREON[1:]

    def test_bulbasquirtle_phoneme_sequence(self):
        cands = generate_candidates(BULBASAUR, SQUIRTLE)
        assert len(cands) == 1
        c = cands[0]
        # bulbasaur trimmed at its S (index 5) + squirtle minus its leading S
        assert list(c.phonemes) == [
            "B",
            "AH0",
            "L",
            "B",
            "AE1",
            "S",
            "K",
            "W",
            "ER1",
            "T",
            "AH0",
            "L",
        ]
        assert c.splice_point == "S"

    def test_one_way_asymmetry_squirtle_plus_bulbasaur_has_no_splice(self):
        # Bulbasaur leads with B, which doesn't appear in Squirtle -> no candidate.
        assert generate_candidates(SQUIRTLE, BULBASAUR) == []

    def test_multiple_splice_positions_when_phoneme_recurs(self):
        # Splice phoneme L occurs twice in the left source -> two candidates.
        left = ["L", "AH0", "L", "AH0"]
        right = ["L", "IY1"]
        cands = generate_candidates(left, right)
        # position 0 -> [L, IY1] == right (degenerate, dropped);
        # position 2 -> [L, AH0, L, IY1] (kept)
        assert [list(c.phonemes) for c in cands] == [["L", "AH0", "L", "IY1"]]


class TestDegenerate:
    def test_mewtwo_plus_two_is_degenerate(self):
        # Result reproduces Mewtwo verbatim (stress-collapsed) -> discarded.
        assert generate_candidates(MEWTWO, TWO) == []

    def test_identical_leading_phonemes_are_degenerate(self):
        # left leads V, right leads V -> the only splice reproduces the right source.
        assert generate_candidates(["V", "AH0"], ["V", "IY0"]) == []

    def test_is_degenerate_predicate(self):
        assert is_degenerate(["M", "Y", "UW1", "T", "UW2"], MEWTWO, TWO) is True
        assert is_degenerate(["V", "IY0"], ["V", "AH0"], ["V", "IY0"]) is True
        assert (
            is_degenerate(["IY1", "V", "EY1", "P", "ER0", "IY0", "N"], EEVEE, VAPOREON)
            is False
        )


class TestInternalSplice:
    def test_internal_is_off_by_default(self):
        # With internal off, the right source is never head-trimmed.
        for c in generate_candidates(BULBASAUR, SQUIRTLE):
            assert c.internal is False
            assert c.right_start == 1

    def test_internal_flag_yields_extra_head_trimmed_candidates(self):
        # right = [P, AE1, L] ; left contains AE internally.
        # Standard: splice phoneme P -> left has no P -> no standard candidate.
        # Internal: hinge AE (right index 1) -> left trimmed + right head trimmed.
        left = ["K", "AE1", "T"]
        right = ["P", "AE1", "L"]
        assert generate_candidates(left, right, internal=False) == []
        internal = generate_candidates(left, right, internal=True)
        assert any(
            c.internal and list(c.phonemes) == ["K", "AE1", "L"] for c in internal
        )

    def test_candidate_is_hashable_frozen(self):
        c = generate_candidates(EEVEE, VAPOREON)[0]
        assert isinstance(c, SpliceCandidate)
        assert hash(c)  # frozen dataclass — usable in sets/dedup


class TestSanitize:
    def test_nfkd_strips_diacritics(self):
        assert sanitize("Évaporeon!") == "evaporeon"

    def test_strips_non_az_and_lowercases(self):
        assert sanitize("Farfetch'd") == "farfetchd"
        assert sanitize("Mr. Mime") == "mrmime"
        assert sanitize("Nidoran♀") == "nidoran"


class TestAlign:
    def test_eevee_v_boundary(self):
        # IY1='ee'(0-2), V='v'(2-3): phoneme index 2 (IY0) starts at letter 3.
        b = align("eevee", EEVEE)
        assert b[2] == 3

    def test_squirtle_leading_s_span(self):
        # leading S -> 's', so the rest of the word begins at letter 1.
        b = align("squirtle", SQUIRTLE)
        assert b[1] == 1

    def test_bulbasaur_s_boundary(self):
        # B,AH,L,B,AE,S each one letter: the S span ends at letter 6 ('bulbas').
        b = align("bulbasaur", BULBASAUR)
        assert b[6] == 6


class TestCanonicalSpelling:
    def test_evaporeon_polished(self):
        c = generate_candidates(EEVEE, VAPOREON)[0]
        # 'eev' + 'aporeon' -> word-start doubled vowel collapses -> 'evaporeon'
        assert (
            canonical_spelling(c, "eevee", EEVEE, "vaporeon", VAPOREON) == "evaporeon"
        )

    def test_bulbasquirtle(self):
        c = generate_candidates(BULBASAUR, SQUIRTLE)[0]
        assert (
            canonical_spelling(c, "bulbasaur", BULBASAUR, "squirtle", SQUIRTLE)
            == "bulbasquirtle"
        )

    def test_output_is_clean_lowercase_az(self):
        c = generate_candidates(BULBASAUR, SQUIRTLE)[0]
        s = canonical_spelling(c, "Bulbasaur", BULBASAUR, "Squirtle", SQUIRTLE)
        assert s.isalpha() and s.islower()
