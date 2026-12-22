"""Standard (and opt-in internal) phoneme splicing for manteaux (Pokémonteau ADR-0001).

A manteau is built by splicing an ordered (left source, right source) pair at
a shared phoneme — the hinge. The **standard splice** keeps the right source's
phoneme sequence intact and trims the left source's tail so it ends on the right
source's leading phoneme; the shared phoneme is contributed once, so the seam
disappears. The **internal splice** (``internal=True``) additionally lets the
hinge sit at an internal position in the right source, trimming its head too — an
opt-in difficulty-tier escape hatch, off by default.

Every valid splice position is emitted (Pokémonteau ADR-0009 caps nothing at generation time);
**degenerate** candidates — whose result reproduces a source verbatim once stress
is collapsed — are dropped.

This module is pure (no database / g2p): it operates on phoneme sequences passed
in, so candidate generation can be unit-tested in isolation.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from pymanteau.linguistics.phoneme_pruning import collapse_stress


@dataclass(frozen=True)
class SpliceCandidate:
    """One spliced manteau candidate, with the geometry needed to spell it.

    ``left_cut`` is the last index kept from the left source (inclusive);
    ``right_start`` is the first index kept from the right source. The phoneme
    sequence is therefore ``left[:left_cut + 1] + right[right_start:]``.
    """

    phonemes: tuple[str, ...]
    splice_point: str  # stress-collapsed hinge phoneme
    left_cut: int
    right_start: int
    internal: bool  # True when the right source's head was trimmed
    seam_depth: int = 1  # see :func:`seam_depth`
    contribution_balance: float = 0.0  # see :func:`contribution_balance`


def _clean(sequence) -> list[str]:
    return [p.strip() for p in sequence if p and p.strip()]


def seam_depth(left_phonemes, right_phonemes, left_cut: int, right_hinge: int = 0) -> int:
    """How many phonemes the two sources agree on, running forward from the hinge.

    The largest ``k`` with ``left[left_cut : left_cut + k] == right[right_hinge :
    right_hinge + k]``, stress-collapsed. Always ≥ 1 for a real splice (the hinge
    itself agrees).

    This, not the chain's ``seam_score``, is what measures a seam. A standard
    splice is ``left[:cut + 1] + right[1:]``, so every adjacent pair in the result
    already occurs inside one source name — no bigram model can see the seam at
    all. What makes ``charmarouge`` (AA R M shared) better than ``evaporeon`` (V
    shared) is how far the two words run together, which is this number.
    """
    left = [collapse_stress(p) for p in _clean(left_phonemes)]
    right = [collapse_stress(p) for p in _clean(right_phonemes)]
    k = 0
    while (
        left_cut + k < len(left)
        and right_hinge + k < len(right)
        and left[left_cut + k] == right[right_hinge + k]
    ):
        k += 1
    return k


def contribution_balance(left_unique: int, right_len: int, depth: int, right_hinge: int = 0) -> float:
    """How evenly the two sources show in the blend: 0.5 is an even split, near 0
    means one source was all but erased (``heron`` = heracross + aron).

    ``left_unique`` is the left phonemes before the hinge (= ``left_cut``); the
    right's unique share is what survives past the shared run. Ratio of the
    smaller share to the total.
    """
    right_unique = max(right_len - right_hinge - depth, 0)
    total = left_unique + right_unique
    return min(left_unique, right_unique) / total if total else 0.0


def is_degenerate(result_phonemes, left_phonemes, right_phonemes) -> bool:
    """True if the spliced result reproduces a source verbatim (stress-collapsed).

    Covers both stated cases: suffix-containment (Mewtwo + Two ⇒ "Mewtwo", the
    result equals the left source) and identical leading phonemes (the result
    equals the right source). An empty result is degenerate too.
    """
    result = [collapse_stress(p) for p in _clean(result_phonemes)]
    left = [collapse_stress(p) for p in _clean(left_phonemes)]
    right = [collapse_stress(p) for p in _clean(right_phonemes)]
    return not result or result == left or result == right


def generate_candidates(
    left_phonemes, right_phonemes, *, internal: bool = False
) -> list[SpliceCandidate]:
    """All non-degenerate splice candidates for an ordered (left, right) pair.

    Standard splice (``internal=False``): the hinge is the right source's leading
    phoneme; one candidate per occurrence of that phoneme in the left source.
    Internal splice (``internal=True``): additionally allows the hinge to be any
    phoneme of the right source, trimming the right source's head to it.
    """
    left = _clean(left_phonemes)
    right = _clean(right_phonemes)
    if not left or not right:
        return []

    right_hinge_positions = range(len(right)) if internal else range(1)
    seen: set[tuple[str, ...]] = set()
    candidates: list[SpliceCandidate] = []

    for j in right_hinge_positions:
        hinge = right[j]
        for i in range(len(left)):
            if collapse_stress(left[i]) != collapse_stress(hinge):
                continue
            phonemes = tuple(left[: i + 1] + right[j + 1 :])
            if is_degenerate(phonemes, left, right):
                continue
            if phonemes in seen:
                continue
            seen.add(phonemes)
            depth = seam_depth(left, right, i, j)
            candidates.append(
                SpliceCandidate(
                    phonemes=phonemes,
                    splice_point=collapse_stress(hinge),
                    left_cut=i,
                    right_start=j + 1,
                    internal=j > 0,
                    seam_depth=depth,
                    contribution_balance=contribution_balance(i, len(right), depth, j),
                )
            )
    return candidates


# ----------------------------------------------------------------------
# Canonical spelling: project the spliced phonemes back to letters.
#
# We align each source word's letters to its phoneme sequence, take the left
# word's letters through the hinge phoneme and the right word's letters after
# its surviving lead, then apply a light orthographic polish. The spelling is
# best-effort: a faithful projection yields e.g. "eevaporeon"; the polish
# collapses a doubled vowel at the word start / a duplicated letter at the seam
# to reach the hand-tuned "evaporeon". The polish is heuristic and can misfire
# on names that legitimately double a letter there.
# ----------------------------------------------------------------------

_VOWEL_LETTERS = set("aeiou")

# Stress-collapsed ARPAbet -> common grapheme realizations, used to anchor the
# alignment. Anything unmatched falls back to a single letter, so this need not
# be exhaustive — only good enough to find the hinge and lead boundaries.
ARPABET_GRAPHEMES: dict[str, list[str]] = {
    # consonants
    "B": ["bb", "b"],
    "CH": ["tch", "ch"],
    "D": ["dd", "d"],
    "DH": ["th"],
    "F": ["ff", "ph", "gh", "f"],
    "G": ["gg", "gu", "g"],
    "HH": ["wh", "h"],
    "JH": ["dge", "ge", "j", "g"],
    "K": ["ck", "ch", "qu", "cc", "k", "c", "q"],
    "L": ["ll", "le", "l"],
    "M": ["mm", "m"],
    "N": ["nn", "kn", "n"],
    "NG": ["ng", "n"],
    "P": ["pp", "p"],
    "R": ["rr", "wr", "r"],
    "S": ["ss", "sc", "ce", "ci", "s", "c"],
    "SH": ["ssi", "ti", "sh", "ci", "s"],
    "T": ["tt", "ed", "t"],
    "TH": ["th"],
    "V": ["v", "f"],
    "W": ["wh", "w", "u"],
    "Y": ["y", "i", "j"],
    "Z": ["zz", "s", "z", "x"],
    "ZH": ["si", "s", "g", "z"],
    # vowels
    "IY": ["ee", "ea", "ie", "ei", "e", "y", "i"],
    "IH": ["i", "y", "e"],
    "EH": ["ea", "e", "a"],
    "EY": ["eigh", "aigh", "ai", "ay", "ey", "ea", "a", "e"],
    "AE": ["ai", "a"],
    "AA": ["augh", "ah", "a", "o"],
    "AH": ["ou", "a", "e", "i", "o", "u"],
    "AO": ["ough", "augh", "aw", "au", "al", "o", "a"],
    "AW": ["ough", "ow", "ou"],
    "AY": ["igh", "ye", "ie", "ai", "y", "i"],
    "ER": ["ear", "eur", "er", "ir", "ur", "or", "ar", "re", "r"],
    "OW": ["ough", "oa", "ow", "oe", "o"],
    "OY": ["oy", "oi"],
    "UH": ["oo", "ou", "u", "o"],
    "UW": ["ough", "ew", "oo", "ue", "ui", "ou", "u", "o"],
}


def sanitize(text: str) -> str:
    """Reduce a word to a clean ``[a-z]`` string: NFKD normalize, strip
    diacritics, lowercase, drop everything that isn't ``a``-``z``. This is the
    same normalization player guesses are graded against (Pokémonteau ADR-0008)."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    no_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    return "".join(c for c in no_marks.lower() if "a" <= c <= "z")


def _proportional_boundaries(n_letters: int, n_phonemes: int) -> list[int]:
    """Fallback when the aligner can't consume the word: even letter slices."""
    if n_phonemes == 0:
        return [0, n_letters] if n_letters else [0]
    return [round(k * n_letters / n_phonemes) for k in range(n_phonemes + 1)]


def align(word: str, phonemes) -> list[int]:
    """Monotonically align a word's letters to its phoneme sequence.

    Returns letter-boundary offsets of length ``n_phonemes + 1`` such that
    phoneme ``k`` (0-based) spans ``word[boundaries[k]:boundaries[k + 1]]``.
    The alignment prefers known grapheme realizations, falls back to a single
    arbitrary letter, and may treat a phoneme as silent (zero letters).
    """
    letters = word
    bases = [collapse_stress(p) for p in phonemes if p and p.strip()]
    n, m = len(letters), len(bases)
    if m == 0:
        return [0, n] if n else [0]

    neg = float("-inf")
    score = [[neg] * (n + 1) for _ in range(m + 1)]
    consumed = [[None] * (n + 1) for _ in range(m + 1)]
    score[0][0] = 0.0

    for k in range(1, m + 1):
        cands = ARPABET_GRAPHEMES.get(bases[k - 1], [])
        for i in range(0, n + 1):
            best, best_len = neg, None
            for g in cands:  # known grapheme — favour longer, specific matches
                length = len(g)
                if (
                    i - length >= 0
                    and letters[i - length : i] == g
                    and score[k - 1][i - length] > neg
                ):
                    s = score[k - 1][i - length] + 100 + 2 * length
                    if s > best:
                        best, best_len = s, length
            for length in range(1, 5):  # arbitrary span — favour shorter
                if i - length >= 0 and score[k - 1][i - length] > neg:
                    s = score[k - 1][i - length] + (10 - length)
                    if s > best:
                        best, best_len = s, length
            if score[k - 1][i] > neg:  # silent phoneme
                s = score[k - 1][i] + 1
                if s > best:
                    best, best_len = s, 0
            score[k][i], consumed[k][i] = best, best_len

    if score[m][n] == neg:
        return _proportional_boundaries(n, m)

    boundaries = [0] * (m + 1)
    boundaries[m] = n
    i = n
    for k in range(m, 0, -1):
        i -= consumed[k][i]
        boundaries[k - 1] = i
    return boundaries


def _polish(left_prefix: str, right_suffix: str) -> str:
    """Light orthographic cleanup at the seam and word start."""
    seam = len(left_prefix)
    s = left_prefix + right_suffix
    if not s:
        return s
    if 0 < seam < len(s) and s[seam - 1] == s[seam]:  # duplicated letter at the seam
        s = s[:seam] + s[seam + 1 :]
    if (
        len(s) >= 2 and s[0] == s[1] and s[0] in _VOWEL_LETTERS
    ):  # doubled vowel at start
        s = s[1:]
    return s


def canonical_spelling(
    candidate: SpliceCandidate,
    left_word: str,
    left_phonemes,
    right_word: str,
    right_phonemes,
) -> str:
    """Project a splice candidate's phonemes back to a clean ``[a-z]`` spelling
    via the two source words' letters (see module note for the best-effort caveat)."""
    left_clean = sanitize(left_word)
    right_clean = sanitize(right_word)
    left_bounds = align(left_clean, left_phonemes)
    right_bounds = align(right_clean, right_phonemes)

    left_prefix = left_clean[: left_bounds[candidate.left_cut + 1]]
    right_suffix = right_clean[right_bounds[candidate.right_start] :]
    return _polish(left_prefix, right_suffix)
