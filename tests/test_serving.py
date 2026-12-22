"""Grading and serving payloads (ported from Pokémonteau issues #06, #08, #09)."""
from datetime import date

from pymanteau.economy import PuzzleSession
from pymanteau.serving import (
    daily_payload,
    grade_source_guess,
    grade_word,
    normalize_name,
    score_letters,
    session_payload,
)
from pymanteau.store import Daily
from tests import fixture_site

DAY = Daily(date(2026, 12, 22), 1, "eevee", "vaporeon", "V", "evaporeon")


class TestGradeWord:
    def test_exact_match_after_sanitization_is_correct(self):
        # The canonical spelling is stored already-sanitized; the guess is
        # sanitized (NFKD -> strip diacritics -> [a-z] -> lower) before comparison.
        assert grade_word("Evaporeon", "evaporeon") is True

    def test_near_miss_is_not_correct(self):
        assert grade_word("evaporean", "evaporeon") is False
        assert grade_word("evaporeo", "evaporeon") is False
        assert grade_word("", "evaporeon") is False

    def test_grading_absorbs_case_diacritics_and_punctuation(self):
        # Same normalization player guesses are graded against (ADR-0008).
        for guess in ["  Évaporéon!! ", "EVAPOREON", "e-v-a-p-o-r-e-o-n"]:
            assert grade_word(guess, "evaporeon") is True


class TestScoreLetters:
    def _statuses(self, guess, canonical):
        return [cell["status"] for cell in score_letters(guess, canonical)]

    def test_exact_match_is_all_green(self):
        cells = score_letters("evaporeon", "evaporeon")
        assert [c["status"] for c in cells] == ["correct"] * 9
        assert "".join(c["letter"] for c in cells) == "evaporeon"

    def test_no_overlap_is_all_gray(self):
        assert self._statuses("mmmmm", "abode") == ["absent"] * 5

    def test_green_yellow_gray_mix(self):
        # canonical "speed"; guess "erase": one e in place would be green, but
        # here none align — the e's and s find unplaced copies (yellow), r/a miss.
        assert self._statuses("erase", "speed") == [
            "present",  # e — speed has e's free
            "absent",  # r
            "absent",  # a
            "present",  # s — speed has an s free
            "present",  # e — second e still available
        ]

    def test_sanitizes_before_scoring(self):
        # Punctuation/case/diacritics are stripped just like grading (ADR-0008),
        # so the feedback lines up with the canonical letters.
        assert self._statuses("Évaporéon!", "evaporeon") == ["correct"] * 9

    def test_duplicate_letters_only_color_up_to_target_count(self):
        # Target "abode" has a single 'd'. Guess "added" has three: the in-place
        # 'a' greens, exactly one stray 'd' goes yellow, the rest are gray.
        statuses = self._statuses("added", "abode")
        assert statuses == ["correct", "present", "absent", "present", "absent"]
        # Of the three 'd' positions (1, 2, 4), only one can be yellow.
        assert sum(statuses[p] == "present" for p in (1, 2, 4)) == 1

    def test_green_claims_its_copy_before_yellow(self):
        # Target "stove" has a single 'o'; guess "tooth" greens the in-place 'o'
        # (pos 2), so the other 'o' (pos 1) has no copy left and goes gray.
        assert self._statuses("tooth", "stove") == [
            "present",  # t — stove's one t is still free
            "absent",  # o — claimed by the green below
            "correct",  # o — in place
            "absent",  # t — the only t was already taken yellow
            "absent",  # h — not in stove
        ]


class TestNormalizeName:
    def test_slug_names_are_idempotent(self):
        for slug in ("exeggutor-alola", "stoutland", "ho-oh", "porygon2", "absol-mega-z"):
            assert normalize_name(slug) == slug

    def test_case_spaces_punctuation_and_diacritics(self):
        assert normalize_name("  Exeggutor-Alola ") == "exeggutor-alola"
        assert normalize_name("Mr. Mime") == "mr-mime"
        assert normalize_name("Flabébé") == "flabebe"
        assert normalize_name("Ho_Oh") == "ho-oh"


class TestGradeSourceGuess:
    LEFT, RIGHT = "exeggutor-alola", "stoutland"

    def test_correct_left_and_right(self):
        assert grade_source_guess("exeggutor-alola", self.LEFT, self.RIGHT) == "left"
        assert grade_source_guess("stoutland", self.LEFT, self.RIGHT) == "right"

    def test_order_insensitive_and_normalized(self):
        # Order-insensitivity is inherent: a guess is matched against BOTH sources,
        # so the right-source name resolves to "right" however it's submitted.
        assert grade_source_guess("Stoutland", self.LEFT, self.RIGHT) == "right"
        assert grade_source_guess(" exeggutor-alola ", self.LEFT, self.RIGHT) == "left"

    def test_miss_and_empty(self):
        assert grade_source_guess("pikachu", self.LEFT, self.RIGHT) is None
        assert grade_source_guess("", self.LEFT, self.RIGHT) is None

    def test_any_pair_that_spells_the_word_is_correct(self):
        """#168 ``hinfernape`` was scheduled as hippopotas + infernape, but four
        other hi- Pokémon spell it identically (ADR-0017). Past ambiguous puzzles
        stay as they are; the grader accepts every pair that fits."""
        alternatives = [("hitmonlee", "infernape"), ("hippowdon", "infernape")]
        grade = lambda g: grade_source_guess(g, "hippopotas", "infernape", alternatives=alternatives)
        assert grade("hippopotas") == "left"
        assert grade("Hitmonlee") == "left"
        assert grade("hippowdon") == "left"
        assert grade("infernape") == "right"
        assert grade("hitmontop") is None  # not in this puzzle's pool rows




class TestDisplayNames:
    def test_a_display_name_matches_its_id(self):
        names = {"mr-mime": "Mr. Mime", "foxparks": "Foxparks"}
        assert grade_source_guess("Mr. Mime", "mr-mime", "foxparks", names=names) == "left"
        assert grade_source_guess("MR MIME", "foxparks", "mr-mime", names=names) == "right"


class TestPayloads:
    def setup_method(self):
        self.site = fixture_site.site(hints=fixture_site.hints())

    def test_daily_payload_offers_hints_without_values(self):
        payload = daily_payload(self.site, DAY)
        assert payload["targets"]["word"]["letter_count"] == 9
        assert payload["targets"]["left_source"]["revealable_fields"] == ["color", "entry"]
        text = str(payload)
        for secret in ("eevee", "vaporeon", "evaporeon", "brown"):
            assert secret not in text

    def test_a_giveaway_is_never_offered(self):
        # Vaporeon's color is unique in the fixture table, so it names the answer.
        assert "color" not in daily_payload(self.site, DAY)["targets"]["right_source"]["revealable_fields"]

    def test_fresh_session_hides_everything(self):
        out = session_payload(self.site, DAY, PuzzleSession.new())
        assert out["bank"] == 200
        assert all(t["revealed"] == {} and "answer" not in t for t in out["targets"].values())

    def test_bought_hints_resolve_and_closed_targets_show_display_names(self):
        s = PuzzleSession.new()
        s.buy_hint("left", "color", 5)
        s.lock_in("right")
        s.buy_structural_reveal("first_letter")
        out = session_payload(self.site, DAY, s)
        assert out["targets"]["left"]["revealed"] == {"color": "brown"}
        assert out["targets"]["right"]["answer"] == "Vaporeon"
        assert out["targets"]["word"]["revealed"] == {"first_letter": "e"}
