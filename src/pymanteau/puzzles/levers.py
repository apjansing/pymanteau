"""The four continuous difficulty levers (Pokémonteau ADR-0005, defined in ADR-0011).

Every candidate carries a lever vector — ``obscurity``, ``cleverness``,
``reveal_economy_tightness``, ``overlap_length`` — each normalized to ``[0, 1]``.
Day selection takes the candidate nearest the day's **lever target**, which comes
from the seed entry's profile (a corpus may supply one; Pokémon projects base
stats onto levers) or, failing that, from the date hash.

Two phases, both pure:
  1. ``compute_features`` — raw, un-normalized per-candidate lever inputs.
  2. ``normalize_levers`` — pool-relative min-max scaling into ``[0, 1]``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from pymanteau.linguistics.phoneme_pruning import phoneme_containment

LEVER_NAMES = (
    "obscurity",
    "cleverness",
    "reveal_economy_tightness",
    "overlap_length",
)


@dataclass(frozen=True)
class LeverFeatures:
    """Raw, un-normalized per-candidate lever inputs."""

    obscurity: float  # mean corpus order number of the source pair
    cleverness: float  # contribution balance — how evenly both sources show
    reveal_economy: float  # count of revealable facts across both sources
    overlap_length: float  # distinct phonemes shared by the two names (not seam quality)


@dataclass(frozen=True)
class Levers:
    """A normalized lever vector — every component in ``[0, 1]``."""

    obscurity: float
    cleverness: float
    reveal_economy_tightness: float
    overlap_length: float

    def as_vector(self) -> tuple[float, float, float, float]:
        """Components in ``LEVER_NAMES`` order."""
        return (
            self.obscurity,
            self.cleverness,
            self.reveal_economy_tightness,
            self.overlap_length,
        )

    @classmethod
    def from_mapping(cls, values: Mapping[str, float]) -> "Levers":
        """Levers from ``{lever name: value}``; missing levers are 0."""
        return cls(*(float(values.get(name, 0.0)) for name in LEVER_NAMES))


@dataclass(frozen=True)
class LeverBounds:
    """Pool-relative ``(min, max)`` for each raw feature, used to scale to [0, 1]."""

    obscurity: tuple[float, float]
    cleverness: tuple[float, float]
    reveal_economy: tuple[float, float]
    overlap_length: tuple[float, float]


def compute_features(
    *,
    left_phonemes,
    right_phonemes,
    contribution_balance: float,
    avg_order: float,
    fact_count: float,
) -> LeverFeatures:
    """Extract the raw lever features for one candidate.

    - ``obscurity`` — the pair's mean corpus order number (dex number, release
      order...), a crude popularity proxy.
    - ``cleverness`` — the candidate's contribution balance: a blend where both
      sources audibly survive lands better than one that erases a source. Seam
      depth is deliberately not a lever: almost every candidate is depth 1, so it
      would cluster at 0; the depth floor and quotas govern it instead.
    - ``reveal_economy`` — how many revealable facts the two sources expose.
    - ``overlap_length`` — how many distinct (stress-collapsed) phonemes the two
      names share anywhere. Says nothing about the seam itself.
    """
    overlap = len(
        set(phoneme_containment(left_phonemes))
        & set(phoneme_containment(right_phonemes))
    )
    return LeverFeatures(
        obscurity=float(avg_order),
        cleverness=float(contribution_balance),
        reveal_economy=float(fact_count),
        overlap_length=float(overlap),
    )


def _minmax(value: float, low: float, high: float) -> float:
    """Min-max scale into ``[0, 1]``; a degenerate range maps to a neutral 0.5."""
    if high <= low:
        return 0.5
    return max(0.0, min(1.0, (value - low) / (high - low)))


def normalize_levers(features: LeverFeatures, bounds: LeverBounds) -> Levers:
    """Scale raw features to ``[0, 1]`` against pool-relative bounds.

    ``reveal_economy_tightness`` is inverted: the *more* facts the sources
    expose, the *looser* the economy, so tightness = 1 - normalized facts.
    """
    return Levers(
        obscurity=_minmax(features.obscurity, *bounds.obscurity),
        cleverness=_minmax(features.cleverness, *bounds.cleverness),
        reveal_economy_tightness=1.0
        - _minmax(features.reveal_economy, *bounds.reveal_economy),
        overlap_length=_minmax(features.overlap_length, *bounds.overlap_length),
    )


def normalize_vectors(
    raw: Mapping[str, Mapping[str, float]], slots: Sequence[str]
) -> dict[str, dict[str, float]]:
    """Per-slot min-max normalize each entry's vector across the population.

    Each slot is scaled to ``[0, 1]`` against that slot's own min/max over every
    vector in ``raw``; a missing value or a degenerate slot maps to a neutral 0.5.
    Corpora use it to turn raw stats into lever profiles.
    """
    if not raw:
        return {}
    spans: dict[str, tuple[float, float]] = {}
    for slot in slots:
        values = [float(v[slot]) for v in raw.values() if v.get(slot) is not None]
        spans[slot] = (min(values), max(values)) if values else (0.0, 0.0)

    def scale(value, low: float, high: float) -> float:
        if value is None or high <= low:
            return 0.5
        return max(0.0, min(1.0, (float(value) - low) / (high - low)))

    return {
        name: {slot: scale(vec.get(slot), *spans[slot]) for slot in slots}
        for name, vec in raw.items()
    }


def lever_distance(a: Levers, b: Levers) -> float:
    """Euclidean distance in lever space — what day selection minimizes between
    a candidate's levers and the day's target."""
    return sum((x - y) ** 2 for x, y in zip(a.as_vector(), b.as_vector())) ** 0.5
