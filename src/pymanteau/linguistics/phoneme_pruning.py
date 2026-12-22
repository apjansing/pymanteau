"""Pure stress-collapsing and candidate-pruning helpers behind Pokémonteau ADR-0002.

A right source is a viable splice partner for a left source only if the
right source's leading phoneme appears in the left source's phoneme containment
set. These functions express that rule with no g2p dependency, so it can be
unit-tested in isolation; ``viable_pairs`` applies it to a whole corpus.

Stress is collapsed throughout: ``EY1`` and ``EY0`` are the same phoneme for
pruning purposes, so vowel splice points match across stress.
"""
from __future__ import annotations

from typing import Iterable, Mapping, Optional, Sequence


def collapse_stress(phoneme: str) -> str:
    """Drop an ARPAbet stress-digit suffix: ``EY1`` -> ``EY``, ``V`` -> ``V``."""
    p = (phoneme or "").strip()
    if p and p[-1].isdigit():
        return p[:-1]
    return p


def _clean(sequence: Iterable[str]) -> list[str]:
    """Drop empty / whitespace-only tokens from a phoneme sequence."""
    return [p.strip() for p in sequence if p and p.strip()]


def leading_phoneme(sequence: Iterable[str]) -> Optional[str]:
    """The stress-collapsed first phoneme of a sequence, or ``None`` if empty."""
    cleaned = _clean(sequence)
    if not cleaned:
        return None
    return collapse_stress(cleaned[0])


def phoneme_containment(sequence: Iterable[str]) -> list[str]:
    """Distinct stress-collapsed phonemes in a sequence, in first-seen order."""
    seen: set[str] = set()
    ordered: list[str] = []
    for token in _clean(sequence):
        base = collapse_stress(token)
        if base not in seen:
            seen.add(base)
            ordered.append(base)
    return ordered


def is_viable_right_source(
    left_sequence: Iterable[str], right_sequence: Iterable[str]
) -> bool:
    """True if ``right`` can be the right source of a standard splice on ``left``.

    The standard splice (Pokémonteau ADR-0001) keeps the right source intact and trims the
    left at the right source's leading phoneme; that is only possible when the
    right source's leading phoneme appears somewhere in the left source's
    phoneme containment set (Pokémonteau ADR-0002).
    """
    right_lead = leading_phoneme(right_sequence)
    if right_lead is None:
        return False
    return right_lead in set(phoneme_containment(left_sequence))


def viable_pairs(
    sequences: Mapping[str, Sequence[str]], names: Optional[Iterable[str]] = None
) -> list[tuple[str, str]]:
    """Every ordered ``(left, right)`` pair among ``names`` where ``right`` is a
    viable right source for ``left`` (``is_viable_right_source``), sorted.

    Indexes names by leading phoneme once, so each left only visits the rights
    that start with one of its own phonemes — the lookup Pokémonteau's
    old graph edges provided, done in memory.
    """
    names = sorted(set(sequences if names is None else names) & set(sequences))
    by_lead: dict[str, list[str]] = {}
    for name in names:
        lead = leading_phoneme(sequences[name])
        if lead is not None:
            by_lead.setdefault(lead, []).append(name)
    pairs: list[tuple[str, str]] = []
    for left in names:
        for phoneme in phoneme_containment(sequences[left]):
            pairs.extend((left, right) for right in by_lead.get(phoneme, ()) if right != left)
    return sorted(pairs)
