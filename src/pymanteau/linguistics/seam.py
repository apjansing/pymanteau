"""Chain seam scoring for candidate manteaux.

The seam is the bigram that bridges the trimmed left tail and the intact right
head of a splice — for ``[IY1, V, EY1, P, ER0, IY0, N]`` spliced at index 1, the
seam is ``V → EY1``. Its plausibility is read straight off the phoneme chain: the
transition weight for that ordered bigram, a normalized probability in ``[0, 1]``
(``count(A→B) / Σ count(A→*)``) trained on plain-text English. A seam sitting on a high-probability bigram scores higher
than one English speakers basically never make; an unobserved transition scores
0.

The scorer holds a plain weights mapping so it can be unit-tested against a fixed
fixture chain; ``SeamScorer.from_snapshot`` loads the real weights from the
committed chain (``phoneme_chain.json``).
"""
from __future__ import annotations

from typing import Iterable, Optional


def _clean(sequence: Iterable[str]) -> list[str]:
    return [p.strip() for p in sequence if p and p.strip()]


def seam_bigram(
    phonemes: Iterable[str], splice_index: int
) -> Optional[tuple[str, str]]:
    """The ordered bigram straddling the seam: ``(hinge, first surviving right)``.

    ``splice_index`` points at the hinge phoneme (a candidate's ``left_cut``).
    Returns ``None`` if there is no phoneme after the hinge to transition into.
    """
    seq = _clean(phonemes)
    if splice_index < 0 or splice_index + 1 >= len(seq):
        return None
    return (seq[splice_index], seq[splice_index + 1])


class SeamScorer:
    """Scores splice seams against a phoneme-chain weights mapping.

    ``weights`` maps an ordered ``(from_phoneme, to_phoneme)`` bigram (stress-
    bearing ARPAbet, as the chain stores it) to its transition weight.
    """

    def __init__(self, weights: dict[tuple[str, str], float]):
        self._weights = weights

    def transition_weight(self, from_phoneme: str, to_phoneme: str) -> float:
        """The chain weight for one ordered bigram (0.0 if never observed)."""
        return self._weights.get((from_phoneme, to_phoneme), 0.0)

    def score(self, phonemes: Iterable[str], splice_index: int) -> float:
        """Seam score for a spliced phoneme sequence cut at ``splice_index``.

        Returns the transition weight of the seam bigram, or 0.0 if the seam has
        no following phoneme to score.
        """
        bigram = seam_bigram(phonemes, splice_index)
        if bigram is None:
            return 0.0
        return self.transition_weight(*bigram)

    def score_candidate(self, candidate) -> float:
        """Seam score for a :class:`~pymanteau.linguistics.splice.SpliceCandidate`,
        scored at the candidate's ``left_cut`` (the hinge position)."""
        return self.score(candidate.phonemes, candidate.left_cut)

    @classmethod
    def from_snapshot(cls, path: Optional[str] = None) -> "SeamScorer":
        """Build a scorer from the committed phoneme-chain snapshot.

        Only observed transitions are present; everything else falls through to
        0.0 at lookup time.
        """
        from pymanteau.linguistics.markov_chain import DEFAULT_SNAPSHOT_PATH, MarkovChain

        return cls(MarkovChain.from_snapshot(path or DEFAULT_SNAPSHOT_PATH).weights())
