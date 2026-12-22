"""Tests for the point-bank economy (ported from Pokémonteau issue #10, ADR-0013).

Pure arithmetic over ``PuzzleSession`` — reveals, wrong guesses, lock-ins, answer
reveals, the bank/score relationship, flooring, and persistence round-trip. No
DB, no Flask.
"""
import pytest

from pymanteau.economy import (
    STARTING_BANK,
    STRUCTURAL_REVEAL_COST,
    TARGET_VALUE,
    WRONG_GUESS_PENALTY,
    PuzzleSession,
    SessionError,
)

FIELD_REVEAL_COST = 5  # a typical hint price; real prices come from a site's schema
SOURCE_TARGET_VALUE = TARGET_VALUE["left"]
WORD_TARGET_VALUE = TARGET_VALUE["word"]


class TestFreshSession:
    def test_starts_at_full_bank_zero_score(self):
        s = PuzzleSession.new()
        assert s.score == 0
        assert s.bank == STARTING_BANK == 200
        assert all(not t.closed and t.remaining == t.value for t in s.targets.values())


class TestReveals:
    def test_field_reveal_deducts_and_records(self):
        s = PuzzleSession.new()
        assert s.buy_hint("left", "types", FIELD_REVEAL_COST) is True
        assert s.targets["left"].remaining == SOURCE_TARGET_VALUE - FIELD_REVEAL_COST
        assert s.targets["left"].revealed == ["types"]
        assert s.bank == STARTING_BANK - FIELD_REVEAL_COST

    def test_repeat_reveal_is_free_and_idempotent(self):
        s = PuzzleSession.new()
        s.buy_hint("left", "types", FIELD_REVEAL_COST)
        before = s.targets["left"].remaining
        assert s.buy_hint("left", "types", FIELD_REVEAL_COST) is False  # already owned
        assert s.targets["left"].remaining == before  # no double charge

    def test_structural_reveal_on_word(self):
        s = PuzzleSession.new()
        s.buy_structural_reveal("first_letter")
        assert s.targets["word"].remaining == WORD_TARGET_VALUE - STRUCTURAL_REVEAL_COST
        assert "first_letter" in s.targets["word"].revealed

    def test_invalid_reveals_raise(self):
        s = PuzzleSession.new()
        with pytest.raises(SessionError):
            s.buy_hint("word", "types", FIELD_REVEAL_COST)  # the word has no hints
        with pytest.raises(SessionError):
            s.buy_structural_reveal("nope")


class TestWrongGuessAndFloor:
    def test_penalty_deducts_per_target(self):
        s = PuzzleSession.new()
        s.wrong_guess("word")
        assert s.targets["word"].remaining == WORD_TARGET_VALUE - WRONG_GUESS_PENALTY["word"]

    def test_target_auto_closes_when_exhausted(self):
        # source value 50, penalty 5 -> 10 wrong guesses drains it to 0 and the
        # target auto-closes & reveals (ADR-0013 update), banking nothing.
        s = PuzzleSession.new()
        for _ in range(10):
            s.wrong_guess("left")
        left = s.targets["left"]
        assert left.remaining == 0
        assert left.closed and not left.locked  # closed, not solved -> 0 banked
        assert s.score == 0
        with pytest.raises(SessionError):
            s.wrong_guess("left")  # exhausted target accepts no more actions


class TestLockInAndAnswerReveal:
    def test_lock_in_banks_remaining_and_closes(self):
        s = PuzzleSession.new()
        s.buy_hint("left", "types", FIELD_REVEAL_COST)  # -5 -> 45
        s.wrong_guess("left")  # -5 -> 40
        banked = s.lock_in("left")
        assert banked == 40
        assert s.score == 40
        assert s.targets["left"].locked and s.targets["left"].closed

    def test_bank_is_unchanged_at_the_moment_of_lock_in(self):
        s = PuzzleSession.new()
        s.buy_structural_reveal("last_letter")  # word 100 -> 90, bank 190
        before = s.bank
        s.lock_in("word")  # moves 90 from open-remaining into score
        assert s.bank == before  # locking secures value, doesn't change the ceiling

    def test_answer_reveal_closes_with_zero_lock_in(self):
        s = PuzzleSession.new()
        s.buy_answer_reveal("right")
        assert s.targets["right"].closed and not s.targets["right"].locked
        assert s.targets["right"].remaining == 0
        assert s.score == 0  # nothing banked
        assert s.bank == STARTING_BANK - SOURCE_TARGET_VALUE  # forfeited the 50

    def test_closed_targets_reject_further_actions(self):
        s = PuzzleSession.new()
        s.lock_in("left")
        for action in (
            lambda: s.wrong_guess("left"),
            lambda: s.buy_hint("left", "color", FIELD_REVEAL_COST),
            lambda: s.lock_in("left"),
            lambda: s.buy_answer_reveal("left"),
        ):
            with pytest.raises(SessionError):
                action()


class TestFullPlaySequence:
    def test_bank_arithmetic_across_a_whole_game(self):
        s = PuzzleSession.new()  # bank 200, score 0
        s.buy_hint("left", "types", FIELD_REVEAL_COST)  # left 50 -> 45
        s.buy_structural_reveal("first_letter")  # word 100 -> 90
        s.wrong_guess("word")  # word 90 -> 80
        assert s.lock_in("word") == 80  # score 80
        s.buy_answer_reveal("right")  # right forfeits 50, banks 0
        assert s.lock_in("left") == 45  # score 80 + 45 = 125

        assert s.score == 125
        assert s.bank == 125  # everything closed -> bank == score
        assert s.targets["right"].closed and not s.targets["right"].locked


class TestPersistenceRoundTrip:
    def test_to_dict_from_dict_preserves_state(self):
        s = PuzzleSession.new()
        s.buy_hint("left", "ability", FIELD_REVEAL_COST)
        s.wrong_guess("word")
        s.lock_in("right")

        restored = PuzzleSession.from_dict(s.to_dict())
        assert restored.score == s.score
        assert restored.bank == s.bank
        for name in s.targets:
            assert restored.targets[name] == s.targets[name]

    def test_to_dict_exposes_score_and_bank(self):
        s = PuzzleSession.new()
        d = s.to_dict()
        assert d["score"] == 0 and d["bank"] == STARTING_BANK
        assert set(d["targets"]) == {"left", "right", "word"}
