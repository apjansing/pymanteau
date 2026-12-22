"""Pure candidate generation for a corpus's puzzle pool.

Composes the linguistics layer into pre-graded pool rows:

  viable pairs -> every standard-splice candidate -> canonical spelling
    -> seam score (informational only; Pokémonteau ADR-0017)
    -> screens: content, ambiguous spelling, contribution balance
    -> pool-relative levers -> difficulty bands.

``generate_pool`` is the single entry point. It touches no storage: the caller
persists the rows (``pymanteau.store`` for SQLite, or a site's own tables).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from importlib import resources
from typing import Iterable, Mapping, Optional

from pymanteau.corpus import Entry, is_eligible
from pymanteau.linguistics.phoneme_pruning import viable_pairs as find_viable_pairs
from pymanteau.linguistics.seam import SeamScorer
from pymanteau.linguistics.splice import canonical_spelling, generate_candidates
from pymanteau.puzzles.levers import (
    LeverBounds,
    LeverFeatures,
    compute_features,
    normalize_levers,
)


@dataclass(frozen=True)
class PoolRow:
    """One pre-graded candidate puzzle.

    The natural key is ``(left_source, right_source, phonemes)``: a regeneration
    refreshes a row's grading in place rather than duplicating it.
    """

    left_source: str
    right_source: str
    splice_point: str
    phonemes: str  # space-joined spliced sequence; natural-key component
    canonical_spelling: str
    seam_score: float
    obscurity: float
    cleverness: float
    reveal_economy_tightness: float
    overlap_length: float
    splice_type: str
    avg_difficulty: Optional[float]
    band: Optional[int]
    pool_status: str
    rejection_reason: Optional[str] = None  # content term / ambiguous_spelling / unbalanced
    seam_depth: Optional[int] = None
    contribution_balance: Optional[float] = None


# --- Content screen ------------------------------------------------------------


def load_blocklist(path=None) -> list[str]:
    """Content-safety terms: one per line; ``#`` comments and blanks ignored.

    Defaults to the list shipped with the package. An unreadable file disables
    the screen (with a warning) rather than stopping generation.
    """
    try:
        if path is None:
            text = resources.files("pymanteau.puzzles").joinpath("content_blocklist.txt").read_text()
        else:
            with open(path) as handle:
                text = handle.read()
    except OSError:
        logging.warning("blocklist unreadable at %s; content screen disabled", path)
        return []
    terms = []
    for line in text.splitlines():
        term = line.split("#", 1)[0].strip().lower()
        if term:
            terms.append(term)
    return terms


def content_flag(
    spelling: str, blocklist, *, sources: Optional[Iterable[str]] = None
) -> Optional[str]:
    """The first blocklisted term this blend *coined*, or ``None``.

    Substring match over the (lowercase ``[a-z]``) canonical spelling, so a term is
    caught mid-word — which is the point, since a splice coins words across its
    seam.

    ``sources`` are the two source names. A term already present inside an
    official name is **not** flagged (*Nosepass* contains "ass"): that is the
    corpus owner's spelling, not something the site produced. Measured over
    Pokémonteau's pool, the exemption removed 3,923 false positives and zero
    genuine hits.

    Known limitation: the exemption is per-term, not per-occurrence, so a blend
    that coins a term at its seam *and* inherits the same term from a source is
    exempted. The human ``rejected`` override is the backstop.
    """
    s = (spelling or "").lower()
    inherent = [re.sub(r"[^a-z]", "", (n or "").lower()) for n in (sources or ())]
    for term in blocklist:
        if not term or term not in s:
            continue
        if any(term in name for name in inherent):
            continue  # the corpus's spelling, not our coinage
        return term
    return None


# --- Structural screens ----------------------------------------------------------

#: Contribution-balance floor (Pokémonteau ADR-0017). Below it one source is all
#: but erased (``heron`` = heracross + aron). Balance takes discrete values (1/3,
#: 3/8, 2/5, …), so 0.35 admits 3/8 and rejects 1/3.
BALANCE_FLOOR = 0.35

#: The structural rejection reasons. A content rejection's reason is the
#: blocklist term itself, so it is "anything not in this set".
AMBIGUOUS_SPELLING = "ambiguous_spelling"
UNBALANCED = "unbalanced"
STRUCTURAL_REASONS = frozenset({AMBIGUOUS_SPELLING, UNBALANCED, "low_seam_score"})


def grade_status(
    *, content_hit: Optional[str], ambiguous: bool, balance: float
) -> tuple[str, Optional[str]]:
    """``(pool_status, rejection_reason)`` for one candidate.

    Content first (the most important reason to record), then the two structural
    screens. The chain seam score is deliberately absent: it only measures the
    right source's opening sounds, so it rejected names, not seams.
    """
    if content_hit:
        return "rejected", content_hit
    if ambiguous:
        return "rejected", AMBIGUOUS_SPELLING
    if balance < BALANCE_FLOOR:
        return "rejected", UNBALANCED
    return "eligible", None


def ambiguous_spellings(rows: Iterable[tuple[str, str, str]]) -> set[str]:
    """Spellings reachable from more than one ``(left, right)`` source pair.

    ``rows`` are ``(left_source, right_source, canonical_spelling)``. Such a puzzle
    has two correct answers to each source guess, so it must never be scheduled.
    One pair reaching the same spelling through two cut points is fine: the answer
    is still unique.
    """
    pairs_by_spelling: dict[str, set[tuple[str, str]]] = {}
    for left, right, spelling in rows:
        pairs_by_spelling.setdefault(spelling, set()).add((left, right))
    return {s for s, pairs in pairs_by_spelling.items() if len(pairs) > 1}


# --- Generation --------------------------------------------------------------------


def _quantile(sorted_values: list[float], q: float) -> float:
    """Linear-interpolated ``q``-quantile of an already-sorted list (numpy default).
    Empty -> 0.0; single value -> that value."""
    n = len(sorted_values)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_values[0]
    pos = q * (n - 1)
    lo = int(pos)
    if lo + 1 >= n:
        return sorted_values[-1]
    frac = pos - lo
    return sorted_values[lo] + frac * (sorted_values[lo + 1] - sorted_values[lo])


@dataclass
class _Candidate:
    """A generated candidate plus the per-source facts needed to grade it."""

    left: Entry
    right: Entry
    candidate: object  # SpliceCandidate
    spelling: str
    seam_score: float
    avg_difficulty: Optional[float]
    features: LeverFeatures


def _bounds_over(features: list[LeverFeatures]) -> LeverBounds:
    """Pool-relative ``(min, max)`` for each raw lever feature; an empty pool maps
    to degenerate ``(0, 0)`` ranges, which ``normalize_levers`` reads as neutral."""
    if not features:
        zero = (0.0, 0.0)
        return LeverBounds(zero, zero, zero, zero)

    def span(attr: str) -> tuple[float, float]:
        values = [getattr(f, attr) for f in features]
        return (min(values), max(values))

    return LeverBounds(
        obscurity=span("obscurity"),
        cleverness=span("cleverness"),
        reveal_economy=span("reveal_economy"),
        overlap_length=span("overlap_length"),
    )


def _avg(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else (a + b) / 2


def generate_pool(
    entries: Mapping[str, Entry],
    pairs: Optional[Iterable[tuple[str, str]]] = None,
    scorer: Optional[SeamScorer] = None,
    *,
    n_bands: int = 1,
    blocklist: Optional[Iterable[str]] = None,
) -> list[PoolRow]:
    """Generate and grade every standard-splice candidate.

    ``entries`` maps id -> ``Entry``. ``pairs`` defaults to every viable ordered
    pair of eligible entries; pass a subset for a quick smoke run (levers and
    bands are pool-relative, so a subset grades against the subset). ``scorer``
    defaults to the bundled phoneme chain and ``blocklist`` to the bundled list.

    A candidate is ``eligible`` if it passes the content screen, its spelling is
    reachable from only one source pair, and its contribution balance clears
    ``BALANCE_FLOOR``; otherwise it is ``rejected`` with a reason. The seam score
    is stored but gates nothing.

    ``n_bands`` slices the eligible pool into equal-count difficulty bands by the
    sources' mean ``difficulty`` (band 0 easiest). With one band, or no
    difficulty data, every row is band 0.
    """
    scorer = scorer or SeamScorer.from_snapshot()
    blocklist = tuple(load_blocklist() if blocklist is None else blocklist)
    if pairs is None:
        eligible_ids = [i for i, e in entries.items() if is_eligible(e)]
        pairs = find_viable_pairs({i: entries[i].phonemes for i in eligible_ids})

    generated: list[_Candidate] = []
    for left_id, right_id in pairs:
        left = entries.get(left_id)
        right = entries.get(right_id)
        if left is None or right is None:
            continue
        if not (is_eligible(left) and is_eligible(right)):
            continue
        avg_order = ((left.order or 0) + (right.order or 0)) / 2  # missing order counts as 0
        for candidate in generate_candidates(left.phonemes, right.phonemes):
            spelling = canonical_spelling(
                candidate, left.name, left.phonemes, right.name, right.phonemes
            )
            if not spelling:  # alignment produced no letters — unspellable
                continue
            generated.append(
                _Candidate(
                    left=left,
                    right=right,
                    candidate=candidate,
                    spelling=spelling,
                    seam_score=scorer.score_candidate(candidate),
                    avg_difficulty=_avg(left.difficulty, right.difficulty),
                    features=compute_features(
                        left_phonemes=left.phonemes,
                        right_phonemes=right.phonemes,
                        contribution_balance=candidate.contribution_balance,
                        avg_order=avg_order,
                        fact_count=left.fact_count + right.fact_count,
                    ),
                )
            )

    ambiguous = ambiguous_spellings((c.left.id, c.right.id, c.spelling) for c in generated)
    grades = [
        grade_status(
            content_hit=content_flag(c.spelling, blocklist, sources=(c.left.name, c.right.name)),
            ambiguous=c.spelling in ambiguous,
            balance=c.candidate.contribution_balance,
        )
        for c in generated
    ]
    eligibility = [status == "eligible" for status, _ in grades]

    # Levers are calibrated to the eligible pool — the set selection draws from —
    # so they spread over selectable candidates. Rejected rows are scaled against
    # those bounds too (clamped).
    bounds = _bounds_over([c.features for c, ok in zip(generated, eligibility) if ok])

    # Difficulty bands are equal-count quantile slices of the eligible pool's mean
    # difficulty: band 0 easiest. A candidate's band is how many edges it clears.
    difficulties = sorted(
        c.avg_difficulty for c, ok in zip(generated, eligibility) if ok and c.avg_difficulty is not None
    )
    if n_bands <= 1:
        band_edges: Optional[list[float]] = []
    elif difficulties:
        band_edges = [_quantile(difficulties, k / n_bands) for k in range(1, n_bands)]
    else:
        band_edges = None

    rows: list[PoolRow] = []
    for g, (status, reason) in zip(generated, grades):
        levers = normalize_levers(g.features, bounds)
        if band_edges == []:
            band: Optional[int] = 0
        elif band_edges is None or g.avg_difficulty is None:
            band = None
        else:
            band = sum(1 for edge in band_edges if g.avg_difficulty > edge)
        rows.append(
            PoolRow(
                left_source=g.left.id,
                right_source=g.right.id,
                splice_point=g.candidate.splice_point,
                phonemes=" ".join(g.candidate.phonemes),
                canonical_spelling=g.spelling,
                seam_score=g.seam_score,
                obscurity=levers.obscurity,
                cleverness=levers.cleverness,
                reveal_economy_tightness=levers.reveal_economy_tightness,
                overlap_length=levers.overlap_length,
                splice_type="standard",
                avg_difficulty=g.avg_difficulty,
                band=band,
                pool_status=status,
                rejection_reason=reason,
                seam_depth=g.candidate.seam_depth,
                contribution_balance=g.candidate.contribution_balance,
            )
        )
    return rows
