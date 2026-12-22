"""Serving and grading a scheduled day (Pokémonteau issues #06, #08, #09).

Pure functions over a scheduled ``Daily`` and a ``Site``, so they're testable
without Flask or a database:

- the word target is graded by strict letter equality against the canonical
  spelling, with Wordle-style per-letter feedback on a miss;
- source guesses are order-insensitive and accept every pair whose blend spells
  the same word (ambiguous legacy rows);
- payloads carry no answer content: values arrive only through a purchased
  reveal or a closed target.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Iterable, Optional

from pymanteau import economy
from pymanteau.linguistics.splice import sanitize


def grade_word(guess: str, canonical_spelling: str) -> bool:
    """True iff the sanitized guess equals the canonical spelling."""
    return sanitize(guess) == canonical_spelling


def score_letters(guess: str, canonical_spelling: str) -> list[dict]:
    """Per-letter feedback for a word guess: ``correct`` (right place),
    ``present`` (elsewhere in the word), ``absent``. Two passes with a remaining-
    letter count so duplicates behave like Wordle."""
    g = sanitize(guess)
    statuses = ["absent"] * len(g)
    remaining = Counter(canonical_spelling)
    for i, ch in enumerate(g):
        if i < len(canonical_spelling) and ch == canonical_spelling[i]:
            statuses[i] = "correct"
            remaining[ch] -= 1
    for i, ch in enumerate(g):
        if statuses[i] != "correct" and remaining[ch] > 0:
            statuses[i] = "present"
            remaining[ch] -= 1
    return [{"letter": ch, "status": st} for ch, st in zip(g, statuses)]


def normalize_name(name: str) -> str:
    """A name or id reduced to a comparison slug: strip diacritics, lowercase,
    spaces/underscores to hyphens, keep ``[a-z0-9-]``, squeeze hyphens.
    ``Mr. Mime`` -> ``mr-mime``; idempotent on clean ids."""
    name = unicodedata.normalize("NFKD", name or "")
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = name.strip().lower().replace(" ", "-").replace("_", "-")
    name = re.sub(r"[^a-z0-9-]", "", name)
    return re.sub(r"-+", "-", name).strip("-")


def grade_source_guess(
    guess: str,
    left: str,
    right: str,
    *,
    names: Optional[dict] = None,
    alternatives: Iterable[tuple[str, str]] = (),
) -> Optional[str]:
    """Which source target a guess locks — ``"left"``, ``"right"`` or ``None``.

    Order-insensitive: the guess is checked against both sources whichever input
    it was typed into. A guess matches an id or its display name (``names`` maps
    id -> display name), compared as normalized slugs. ``alternatives`` are other
    pairs spelling the same word; their sources count too.
    """
    g = normalize_name(guess)
    if not g:
        return None
    names = names or {}

    def matches(entry_id: str) -> bool:
        return g in (normalize_name(entry_id), normalize_name(names.get(entry_id, "")))

    for l, r in [(left, right), *alternatives]:  # scheduled pair first
        if matches(l):
            return "left"
        if matches(r):
            return "right"
    return None


def source_of(daily, target: str) -> str:
    return daily.left_source if target == "left" else daily.right_source


def offered_hints(site, daily, target: str) -> list[str]:
    """Hint keys a player may buy for one source, in schema order: those with a
    value after giveaway suppression."""
    if site.hints is None:
        return []
    values = site.hints.values(source_of(daily, target))
    return [s.key for s in site.hints.schema if values.get(s.key)]


def hint_costs(site) -> dict[str, int]:
    return {s.key: s.cost for s in site.hints.schema} if site.hints else {}


def daily_payload(site, daily) -> dict:
    """The static shape of a day: which hints are offered per source, the free
    letter count, which structural cues are for sale, and the economy constants.
    No answers, no hint values."""
    return {
        "date": daily.puzzle_date.isoformat(),
        "targets": {
            "left_source": {"revealable_fields": offered_hints(site, daily, "left")},
            "right_source": {"revealable_fields": offered_hints(site, daily, "right")},
            "word": {
                "letter_count": len(daily.canonical_spelling),
                "structural_reveals": list(economy.STRUCTURAL_REVEALS),
            },
        },
        "economy": {
            "starting_bank": economy.STARTING_BANK,
            "target_values": economy.TARGET_VALUE,
            "field_reveal_costs": hint_costs(site),
            "structural_reveal_cost": economy.STRUCTURAL_REVEAL_COST,
            "wrong_guess_penalty": economy.WRONG_GUESS_PENALTY,
        },
    }


def _structural(daily, kind: str):
    if kind == "first_letter":
        return daily.canonical_spelling[0]
    if kind == "last_letter":
        return daily.canonical_spelling[-1]
    return None


def _target_state(site, daily, name: str, ts) -> dict:
    """One target's state for the client, with content only for what was bought;
    a closed target also discloses its answer."""
    out = {"locked": ts.locked, "closed": ts.closed, "remaining": ts.remaining, "revealed": {}}
    if name in economy.SOURCE_TARGETS:
        entry_id = source_of(daily, name)
        values = site.hints.values(entry_id) if site.hints else {}
        for key in ts.revealed:
            out["revealed"][key] = values.get(key)
        if ts.closed:
            entry = site.entries.get(entry_id)
            out["answer"] = entry.name if entry else entry_id
            out["has_art"] = bool(site.hints and site.hints.image(entry_id, "art"))
    else:
        for kind in ts.revealed:
            out["revealed"][kind] = _structural(daily, kind)
        if ts.closed:
            out["answer"] = daily.canonical_spelling
    return out


def session_payload(site, daily, session) -> dict:
    """The live economy state: bank, score, and each target's resolved state."""
    return {
        "bank": session.bank,
        "score": session.score,
        "targets": {name: _target_state(site, daily, name, ts) for name, ts in session.targets.items()},
    }
