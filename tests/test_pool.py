"""Tests for pool generation (ported from Pokémonteau's issue #05 tests).

``generate_pool`` assembles viable pairs, splicing + canonical spelling, seam
scoring and levers into pre-graded pool rows, over a small fixture corpus.
"""

import pytest

from pymanteau.corpus import Entry, is_eligible
from pymanteau.linguistics.seam import SeamScorer
from pymanteau.puzzles.pool import ambiguous_spellings, content_flag, generate_pool, load_blocklist


def S(name, phonemes, order=None, difficulty=None, fact_count=0, is_variant=False):
    """An entry whose display name is its id, in Pokémonteau's SourceFacts order."""
    return Entry(
        id=name, name=name, phonemes=tuple(phonemes), order=order,
        difficulty=difficulty, is_variant=is_variant, fact_count=fact_count,
    )

EEVEE = ["IY1", "V", "IY0"]
VAPOREON = ["V", "EY1", "P", "ER0", "IY0", "N"]

# A fixed chain fixture: the Evaporeon seam V -> EY1 is plausible.
FIXTURE_WEIGHTS = {("V", "EY1"): 0.25}


def _scorer():
    return SeamScorer(FIXTURE_WEIGHTS)


class TestTracerBullet:
    def test_one_pair_becomes_one_scored_row(self):
        sources = {
            "eevee": S("eevee", EEVEE, 133, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
        }
        rows = generate_pool(sources, [("eevee", "vaporeon")], _scorer())

        assert len(rows) == 1
        row = rows[0]
        assert row.left_source == "eevee"
        assert row.right_source == "vaporeon"
        assert row.splice_point == "V"
        assert row.canonical_spelling == "evaporeon"
        assert row.seam_score == pytest.approx(0.25)
        assert row.splice_type == "standard"


class TestNoPerPairCap:
    def test_multiple_hinge_positions_yield_multiple_rows(self):
        # Right leads with "T"; "T" appears at two left positions -> two distinct
        # non-degenerate candidates. The pool caps nothing at generation time.
        left = ["K", "AE1", "T", "AH0", "T"]
        right = ["T", "IY1"]
        sources = {
            "katt": S("katt", left, 1, 300, 6),
            "tee": S("tee", right, 2, 300, 6),
        }
        rows = generate_pool(sources, [("katt", "tee")], _scorer())

        assert len(rows) == 2
        assert len({r.phonemes for r in rows}) == 2  # genuinely distinct candidates
        assert all(r.left_source == "katt" and r.right_source == "tee" for r in rows)


class TestSourceEligibility:
    def test_good_source_is_eligible(self):
        assert is_eligible(S("vaporeon", VAPOREON, 134, 525, 8))

    def test_unpronounceable_entry_is_rejected(self):
        assert not is_eligible(S("silent", [], 1, 300, 5))

    def test_mangled_id_is_rejected(self):
        # '"type":-null' is really Type: Null with an id broken by a data parse.
        assert not is_eligible(S('"type":-null', EEVEE, 772, 534, 6))

    def test_variant_is_rejected_base_entry_is_kept(self):
        # Pokémonteau ADR-0014: formes and element variants are not sources.
        assert not is_eligible(S("exeggutor-alola", EEVEE, 103, 530, 8, is_variant=True))
        assert is_eligible(S("exeggutor", EEVEE, 103, 530, 8))


class TestContentSafety:
    def test_content_flag_substring_empty_and_clean(self):
        assert content_flag("evaporeon", ["por"]) == "por"  # embedded substring
        assert content_flag("scunthorpe", ["cunt"]) == "cunt"  # the Scunthorpe case
        assert content_flag("evaporeon", []) is None  # empty list disables the screen
        assert content_flag("evaporeon", ["xyz"]) is None  # no match

    def test_a_term_inside_an_official_name_is_not_our_coinage(self):
        """The corpus owner's spellings are exempt — blocking them buys no safety.

        Measured over the live pool, this exemption removed 3,923 false positives
        and zero genuine hits.
        """
        # Cofagrigus contains "fag"; Nosepass "ass"; Silcoon "coon"; Butterfree "butt".
        assert content_flag("cofaggron", ["fag"], sources=("cofagrigus", "aggron")) is None
        assert content_flag("aggronosepass", ["ass"], sources=("aggron", "nosepass")) is None
        assert content_flag("absilcoon", ["coon"], sources=("absol", "silcoon")) is None
        assert content_flag("abutterfree", ["butt"], sources=("abra", "butterfree")) is None

    def test_a_term_coined_across_the_seam_is_flagged(self):
        """The case that matters: neither source contains it, the splice made it."""
        assert content_flag("espichu", ["spic"], sources=("espeon", "pichu")) == "spic"
        assert (
            content_flag("araquaniggersby", ["nigger"], sources=("araquanid", "diggersby"))
            == "nigger"
        )
        assert content_flag("rapecharunt", ["rape"], sources=("rapidash", "pecharunt")) == "rape"

    def test_omitting_sources_keeps_the_unconditional_behaviour(self):
        assert content_flag("cofaggron", ["fag"]) == "fag"

    def test_source_names_are_compared_letters_only(self):
        """Ids carry hyphens (chien-pao, ho-oh, mr-mime); the spelling does not."""
        assert content_flag("xchienpaox", ["enpa"], sources=("x", "chien-pao")) is None

    def test_the_shipped_blocklist_is_populated(self):
        """Guards the launch-blocking condition: an empty file silently disables the
        screen, which is how this shipped for months."""
        terms = load_blocklist()
        assert len(terms) > 100, f"blocklist looks unpopulated ({len(terms)} terms)"
        assert all(t == t.lower() for t in terms), "terms must be lowercase to match"
        assert all(t.isalpha() for t in terms), "non-alpha terms can never match a [a-z] spelling"

    def _content_pool(self):
        # fleevee+vaporeon ("fleevaporeon", balance 3/8 so it clears the floor —
        # plain evaporeon keeps only the "e" of eevee and is rejected as unbalanced)
        # plus an unrelated second pair.
        weights = {("V", "EY1"): 0.25, ("HB", "TB"): 0.10}
        sources = {
            "fleevee": S("fleevee", ["F", "L"] + EEVEE, 133, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
            "leftb": S("leftb", ["XB", "HB"], 1, 300, 6),
            "rightb": S("rightb", ["HB", "TB"], 2, 300, 6),
        }
        pairs = [("fleevee", "vaporeon"), ("leftb", "rightb")]
        return sources, pairs, SeamScorer(weights)

    def test_content_hit_rejects_with_reason(self):
        # "eva" spans the seam of fleevee+vaporeon: neither "fleevee" nor "vaporeon"
        # contains it, so the splice coined it and the screen must fire.
        sources, pairs, scorer = self._content_pool()
        rows = generate_pool(sources, pairs, scorer, blocklist=["eva"])
        ev = next(r for r in rows if r.left_source == "fleevee")
        assert ev.pool_status == "rejected"
        assert ev.rejection_reason == "eva"

    def test_a_term_inherited_from_a_source_name_does_not_reject(self):
        """"fleevaporeon" contains "por", but so does *vaporeon* — it is Nintendo's
        spelling, not this splice's coinage, so the candidate stays eligible.

        This is the whole reason terms like "ass" can sit in the shipped blocklist
        without rejecting Nosepass and Probopass blends."""
        sources, pairs, scorer = self._content_pool()
        rows = generate_pool(sources, pairs, scorer, blocklist=["por"])
        ev = next(r for r in rows if r.left_source == "fleevee")
        assert ev.pool_status == "eligible"
        assert ev.rejection_reason is None

    def test_clean_candidate_is_eligible_with_no_reason(self):
        sources, pairs, scorer = self._content_pool()
        rows = generate_pool(sources, pairs, scorer)
        ev = next(r for r in rows if r.left_source == "fleevee")
        assert ev.pool_status == "eligible"
        assert ev.rejection_reason is None

    def test_pairs_touching_an_ineligible_source_are_skipped(self):
        sources = {
            "eevee": S("eevee", EEVEE, 133, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
            "ababo": S("ababo", ["V", "AH0"], 1, 212, 5, is_variant=True),
        }
        pairs = [("eevee", "vaporeon"), ("eevee", "ababo"), ("ababo", "vaporeon")]
        rows = generate_pool(sources, pairs, _scorer())

        names = {r.left_source for r in rows} | {r.right_source for r in rows}
        assert "ababo" not in names
        assert names == {"eevee", "vaporeon"}


def _seam_pool(scores):
    """Build (sources, pairs, scorer) where each score yields exactly one
    candidate with that seam score, via distinct phonemes per candidate."""
    sources: dict = {}
    pairs: list = []
    weights: dict = {}
    for i, s in enumerate(scores):
        suffix = chr(ord("A") + i)  # distinct, no trailing digit to collapse
        x, h, t = f"X{suffix}", f"H{suffix}", f"T{suffix}"
        weights[(h, t)] = s
        ln, rn = f"left{chr(ord('a') + i)}", f"right{chr(ord('a') + i)}"
        sources[ln] = S(ln, [x, h], i + 1, 300, 6)
        sources[rn] = S(rn, [h, t], i + 1, 300, 6)
        pairs.append((ln, rn))
    return sources, pairs, SeamScorer(weights)


class TestStructuralScreens:
    """ADR-0017: eligibility is structural. The seam score is stored but gates nothing."""

    def test_a_low_seam_score_no_longer_rejects(self):
        sources, pairs, scorer = _seam_pool([0.0, 0.10, 0.20, 0.30])
        rows = generate_pool(sources, pairs, scorer)
        assert {r.pool_status for r in rows} == {"eligible"}

    def test_an_erased_source_is_rejected_as_unbalanced(self):
        # 1 left-only phoneme vs 4 right-only: balance 0.2 < BALANCE_FLOOR.
        sources = {
            "lx": S("lx", ["XA", "HA"], 1, 300, 6),
            "rx": S("rx", ["HA", "TA", "TB", "TC", "TD"], 2, 300, 6),
        }
        [row] = generate_pool(sources, [("lx", "rx")], _scorer())
        assert (row.pool_status, row.rejection_reason) == ("rejected", "unbalanced")
        assert row.contribution_balance == pytest.approx(0.2)

    def test_a_spelling_from_two_pairs_is_rejected_as_ambiguous(self):
        # eevee and "eevie" (same sounds) both splice onto vaporeon as "evaporeon".
        sources = {
            "eevee": S("eevee", EEVEE, 133, 325, 8),
            "eevie": S("eevie", EEVEE, 134, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
        }
        rows = generate_pool(sources, [("eevee", "vaporeon"), ("eevie", "vaporeon")], _scorer())
        assert {r.canonical_spelling for r in rows} == {"evaporeon"}
        assert {r.rejection_reason for r in rows} == {"ambiguous_spelling"}

    def test_content_outranks_the_structural_reasons(self):
        sources = {
            "eevee": S("eevee", EEVEE, 133, 325, 8),
            "eevie": S("eevie", EEVEE, 134, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
        }
        rows = generate_pool(
            sources, [("eevee", "vaporeon"), ("eevie", "vaporeon")], _scorer(), blocklist=["eva"]
        )
        assert {r.rejection_reason for r in rows} == {"eva"}

    def test_rows_carry_depth_and_balance(self):
        # Shared run H T: depth 2; one unique phoneme each side: balance 0.5.
        sources = {
            "ld": S("ld", ["XA", "HA", "TA"], 1, 300, 6),
            "rd": S("rd", ["HA", "TA", "UA"], 2, 300, 6),
        }
        [row] = generate_pool(sources, [("ld", "rd")], _scorer())
        assert row.seam_depth == 2
        assert row.contribution_balance == pytest.approx(0.5)


def _lever_pool(specs):
    """Build (sources, pairs, scorer) from (seam, dex, fields_each) specs; each
    spec yields one candidate whose two sources share that dex and field count,
    so avg_dex == dex and the pair's field count == 2 * fields_each."""
    sources: dict = {}
    pairs: list = []
    weights: dict = {}
    for i, (seam, dex, fields_each) in enumerate(specs):
        suffix = chr(ord("A") + i)
        x, h, t = f"X{suffix}", f"H{suffix}", f"T{suffix}"
        weights[(h, t)] = seam
        ln, rn = f"left{chr(ord('a') + i)}", f"right{chr(ord('a') + i)}"
        sources[ln] = S(ln, [x, h], dex, 300, fields_each)
        sources[rn] = S(rn, [h, t], dex, 300, fields_each)
        pairs.append((ln, rn))
    return sources, pairs, SeamScorer(weights)


class TestPoolRelativeLevers:
    def test_levers_scale_against_the_eligible_pool(self):
        sources, pairs, scorer = _lever_pool(
            [
                (0.10, 500, 5),  # mid dex, mid fields
                (0.20, 100, 2),  # eligible: lowest dex, fewest fields (pair=4)
                (0.30, 500, 8),  # eligible: most fields (pair=16)
                (0.40, 900, 5),  # eligible: highest dex
            ]
        )
        rows = generate_pool(sources, pairs, scorer)
        by_seam = {round(r.seam_score, 2): r for r in rows}

        # obscurity scales over the eligible dex range {100, 500, 900}.
        assert by_seam[0.40].obscurity == pytest.approx(1.0)  # highest dex
        assert by_seam[0.20].obscurity == pytest.approx(0.0)  # lowest dex

        # reveal economy is inverted: most exposed fields -> loosest -> 0.
        assert by_seam[0.30].reveal_economy_tightness == pytest.approx(0.0)  # 16 fields
        assert by_seam[0.20].reveal_economy_tightness == pytest.approx(1.0)  # 4 fields

        for r in rows:
            for v in (
                r.obscurity,
                r.cleverness,
                r.reveal_economy_tightness,
                r.overlap_length,
            ):
                assert 0.0 <= v <= 1.0


def _band_pool(specs):
    """Build (sources, pairs, scorer) from (seam, bst) specs; each spec yields
    one candidate whose two sources share that bst, so avg_difficulty == bst."""
    sources: dict = {}
    pairs: list = []
    weights: dict = {}
    for i, (seam, bst) in enumerate(specs):
        suffix = chr(ord("A") + i)
        x, h, t = f"X{suffix}", f"H{suffix}", f"T{suffix}"
        weights[(h, t)] = seam
        ln, rn = f"left{chr(ord('a') + i)}", f"right{chr(ord('a') + i)}"
        sources[ln] = S(ln, [x, h], i + 1, bst, 6)
        sources[rn] = S(rn, [h, t], i + 1, bst, 6)
        pairs.append((ln, rn))
    return sources, pairs, SeamScorer(weights)


class TestDifficultyBands:
    def test_seven_ascending_equal_count_bands(self):
        # Seven eligible candidates with distinct, increasing BSTs.
        sources, pairs, scorer = _band_pool(
            [
                (0.20, 200),
                (0.30, 300),
                (0.40, 400),
                (0.50, 500),
                (0.60, 600),
                (0.70, 700),
                (0.80, 800),
            ]
        )
        rows = generate_pool(sources, pairs, scorer, n_bands=7)
        eligible = [r for r in rows if r.pool_status == "eligible"]

        band_by_bst = {r.avg_difficulty: r.band for r in eligible}
        assert band_by_bst == {
            200: 0,
            300: 1,
            400: 2,
            500: 3,
            600: 4,
            700: 5,
            800: 6,
        }
        # Ascending and bounded to the 7 bands.
        assert min(band_by_bst.values()) == 0
        assert max(band_by_bst.values()) == 6


def _custom_pool(entries):
    """Build a pool from per-candidate dicts, controlling each source's dex and
    field count independently (seam, ldex, rdex, lf, rf, optional lbst/rbst)."""
    sources: dict = {}
    pairs: list = []
    weights: dict = {}
    for i, e in enumerate(entries):
        sfx = chr(ord("A") + i)
        x, h, t = f"X{sfx}", f"H{sfx}", f"T{sfx}"
        weights[(h, t)] = e["seam"]
        ln, rn = f"l{chr(ord('a') + i)}", f"r{chr(ord('a') + i)}"
        sources[ln] = S(ln, [x, h], e["ldex"], e.get("lbst", 300), e["lf"])
        sources[rn] = S(rn, [h, t], e["rdex"], e.get("rbst", 300), e["rf"])
        pairs.append((ln, rn))
    return sources, pairs, SeamScorer(weights)


class TestPairAggregates:
    def test_avg_difficulty_is_the_pair_mean(self):
        sources = {
            "eevee": S("eevee", EEVEE, 133, 325, 8),
            "vaporeon": S("vaporeon", VAPOREON, 134, 525, 8),
        }
        row = generate_pool(sources, [("eevee", "vaporeon")], _scorer())[0]
        assert row.avg_difficulty == pytest.approx((325 + 525) / 2)  # 425

    def test_splice_type_is_standard_for_every_row(self):
        sources, pairs, scorer = _band_pool([(0.2, 200), (0.3, 300), (0.4, 400)])
        rows = generate_pool(sources, pairs, scorer)
        assert rows and all(r.splice_type == "standard" for r in rows)

    def test_obscurity_is_driven_by_the_mean_dex_number(self):
        # A and B share a mean dex of 200 via different splits; C is higher.
        sources, pairs, scorer = _custom_pool(
            [
                {"seam": 0.05, "ldex": 1, "rdex": 1, "lf": 5, "rf": 5},  # lowest mean
                {"seam": 0.20, "ldex": 100, "rdex": 300, "lf": 4, "rf": 4},  # mean 200
                {"seam": 0.30, "ldex": 200, "rdex": 200, "lf": 4, "rf": 4},  # mean 200
                {"seam": 0.40, "ldex": 900, "rdex": 900, "lf": 4, "rf": 4},  # mean 900
            ]
        )
        rows = generate_pool(sources, pairs, scorer)
        ob = {round(r.seam_score, 2): r.obscurity for r in rows}
        assert ob[0.20] == pytest.approx(ob[0.30])  # same mean -> same obscurity
        assert ob[0.40] > ob[0.20]  # higher mean -> higher obscurity

    def test_reveal_economy_is_driven_by_summed_fields(self):
        # A and B share 4 total fields via different splits; C exposes more.
        sources, pairs, scorer = _custom_pool(
            [
                {"seam": 0.05, "ldex": 1, "rdex": 1, "lf": 9, "rf": 9},  # most fields
                {"seam": 0.20, "ldex": 100, "rdex": 100, "lf": 2, "rf": 2},  # sum 4
                {"seam": 0.30, "ldex": 100, "rdex": 100, "lf": 1, "rf": 3},  # sum 4
                {"seam": 0.40, "ldex": 100, "rdex": 100, "lf": 8, "rf": 8},  # sum 16
            ]
        )
        rows = generate_pool(sources, pairs, scorer)
        tight = {round(r.seam_score, 2): r.reveal_economy_tightness for r in rows}
        assert tight[0.20] == pytest.approx(tight[0.30])  # same total -> same tightness
        assert tight[0.40] < tight[0.20]  # more fields -> looser (lower tightness)


class TestBandsAreOptional:
    def test_one_band_puts_every_row_in_band_zero(self):
        sources, pairs, scorer = _band_pool([(0.2, 200), (0.3, 300), (0.4, 400)])
        rows = generate_pool(sources, pairs, scorer)  # n_bands defaults to 1
        assert {r.band for r in rows} == {0}

    def test_no_difficulty_data_still_generates_band_zero(self):
        sources = {"eevee": S("eevee", EEVEE), "vaporeon": S("vaporeon", VAPOREON)}
        [row] = generate_pool(sources, [("eevee", "vaporeon")], _scorer())
        assert row.band == 0 and row.avg_difficulty is None


class TestDefaults:
    def test_pairs_default_to_every_viable_pair(self):
        sources = {"eevee": S("eevee", EEVEE, 133), "vaporeon": S("vaporeon", VAPOREON, 134)}
        # vaporeon ends on IY0, so it can lead into eevee's IY too: both orders splice.
        pairs = {(r.left_source, r.right_source) for r in generate_pool(sources, scorer=_scorer())}
        assert pairs == {("eevee", "vaporeon"), ("vaporeon", "eevee")}

    def test_spelling_comes_from_the_display_name(self):
        sources = {
            "eevee": Entry("eevee", "Eevée", tuple(EEVEE), 133),
            "vaporeon": Entry("vaporeon", "Vaporeon", tuple(VAPOREON), 134),
        }
        [row] = generate_pool(sources, [("eevee", "vaporeon")], _scorer())
        assert row.canonical_spelling == "evaporeon"  # "Eevée" sanitized


class TestAmbiguousSpellings:
    def test_spelling_from_two_source_pairs_is_ambiguous(self):
        rows = [
            ("dratini", "absol", "drabsca"),
            ("dragonair", "absol", "drabsca"),
            ("eevee", "vaporeon", "evaporeon"),
        ]
        assert ambiguous_spellings(rows) == {"drabsca"}

    def test_one_pair_with_several_splices_is_not_ambiguous(self):
        # Same pair, same spelling via two cut points: still one right answer.
        rows = [("voltorb", "torterra", "voltorterra")] * 2
        assert ambiguous_spellings(rows) == set()
