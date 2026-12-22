"""Point-bank scoring for one puzzle session (Pokémonteau issue #10, ADR-0013).

A pure, storage-agnostic core: ``PuzzleSession`` holds each target's remaining
value and the banked score and applies the scored actions (hint reveals, wrong
guesses, lock-ins, answer reveals). It carries no answer data and no prices
beyond the defaults here: the serving layer passes each hint's cost from the
site's hint schema and persists the state via ``to_dict`` / ``from_dict``.

Each target has a fixed value and a running ``remaining`` that erodes with that
target's reveals and wrong-guess penalties (floored at 0). A correct guess locks
the target in, banking its remaining into ``score``. An answer reveal closes a
target with nothing banked. ``bank`` is ``score + Σ(remaining of open targets)``:
the best final score still reachable.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# --- Targets -----------------------------------------------------------------
WORD_TARGET = "word"
SOURCE_TARGETS = ("left", "right")
TARGETS = ("left", "right", WORD_TARGET)

# --- Calibration (Pokémonteau's values) ---------------------------------------
TARGET_VALUE = {WORD_TARGET: 100, "left": 50, "right": 50}
#: The starting bank — the maximum score a perfect, hint-free run banks.
STARTING_BANK = sum(TARGET_VALUE.values())  # 200
#: One structural cue (first / last letter) on the word target.
STRUCTURAL_REVEAL_COST = 10
#: Per-target wrong-guess penalty — 10% of the target value.
WRONG_GUESS_PENALTY = {WORD_TARGET: 10, "left": 5, "right": 5}
#: The word's purchasable structural cues. Its letter count is always free.
STRUCTURAL_REVEALS = ("first_letter", "last_letter")


class SessionError(ValueError):
    """An invalid action against a session (closed target, unknown reveal, …)."""


@dataclass
class TargetState:
    """One guess target's running economy state."""

    value: int  # fixed initial value
    remaining: int  # erodes with this target's reveals + penalties, floored at 0
    locked: bool = False  # solved via a correct guess (banked its remaining)
    closed: bool = False  # locked OR answer-revealed — accepts no further actions
    revealed: list = field(default_factory=list)  # purchased reveal keys


@dataclass
class PuzzleSession:
    """A player's scoring state for one puzzle (the three guess targets)."""

    targets: dict
    score: int = 0  # banked points; starts at 0 and only rises via lock-ins

    @classmethod
    def new(cls) -> "PuzzleSession":
        return cls(
            targets={
                t: TargetState(value=TARGET_VALUE[t], remaining=TARGET_VALUE[t])
                for t in TARGETS
            }
        )

    @property
    def bank(self) -> int:
        """Best final score still achievable: banked score + open targets' remaining."""
        return self.score + sum(
            t.remaining for t in self.targets.values() if not t.closed
        )

    def _target(self, target: str) -> TargetState:
        ts = self.targets.get(target)
        if ts is None:
            raise SessionError(f"unknown target {target!r}")
        if ts.closed:
            raise SessionError(f"target {target!r} is already closed")
        return ts

    def _spend(self, ts: TargetState, cost: int) -> None:
        ts.remaining = max(0, ts.remaining - cost)
        # Exhausted (value drained to 0) -> auto-close & reveal the answer, so the
        # target ends cleanly instead of accepting endless 0-stakes guesses
        # (ADR-0013 update). Not a "lock-in": nothing is banked.
        if ts.remaining == 0 and not ts.locked:
            ts.closed = True

    def buy_hint(self, target: str, key: str, cost: int) -> bool:
        """Reveal one hint on a source target for ``cost``. Returns False if
        already bought (idempotent — no double charge); raises on a closed or
        unknown target. The caller checks the hint is offered."""
        if target not in SOURCE_TARGETS:
            raise SessionError(f"{target!r} has no hints")
        ts = self._target(target)
        if key in ts.revealed:
            return False
        self._spend(ts, cost)
        ts.revealed.append(key)
        return True

    def buy_structural_reveal(self, kind: str) -> bool:
        """Reveal one structural cue on the word target. Idempotent per kind."""
        if kind not in STRUCTURAL_REVEALS:
            raise SessionError(f"unknown structural reveal {kind!r}")
        ts = self._target(WORD_TARGET)
        if kind in ts.revealed:
            return False
        self._spend(ts, STRUCTURAL_REVEAL_COST)
        ts.revealed.append(kind)
        return True

    def buy_answer_reveal(self, target: str) -> None:
        """End a target with zero lock-in (forfeit its remaining)."""
        ts = self._target(target)
        ts.remaining = 0
        ts.closed = True  # not ``locked`` — an answer reveal is not a solve

    def wrong_guess(self, target: str) -> None:
        """Apply ``target``'s wrong-guess penalty (the input used, for sources)."""
        ts = self._target(target)
        self._spend(ts, WRONG_GUESS_PENALTY[target])

    def lock_in(self, target: str) -> int:
        """Bank a correctly-guessed target's remaining into the score; close it.
        Returns the banked amount."""
        ts = self._target(target)
        banked = ts.remaining
        self.score += banked
        ts.locked = True
        ts.closed = True
        return banked

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "bank": self.bank,
            "targets": {
                name: {
                    "value": t.value,
                    "remaining": t.remaining,
                    "locked": t.locked,
                    "closed": t.closed,
                    "revealed": list(t.revealed),
                }
                for name, t in self.targets.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PuzzleSession":
        return cls(
            score=data.get("score", 0),
            targets={
                name: TargetState(
                    value=t["value"],
                    remaining=t["remaining"],
                    locked=t.get("locked", False),
                    closed=t.get("closed", False),
                    revealed=list(t.get("revealed", [])),
                )
                for name, t in data["targets"].items()
            },
        )
