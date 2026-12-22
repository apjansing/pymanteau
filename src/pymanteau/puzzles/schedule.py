"""Pure day selection for the schedule (Pokémonteau issue #07 / ADR-0015).

Picks a puzzle for each date out of the eligible pool with no storage
dependency. The per-date algorithm:

  weekday -> difficulty band (Monday easiest .. Sunday hardest; one band = every day)
    -> the day's lever target: a seed entry's profile, picked from the band by a
       date hash; or, for a corpus without profiles, the date hash itself
    -> nearest-neighbour eligible candidate in the band, after the cooldown and
       the never-re-serve filter
    -> narrowed to seams at least ``depth_floor`` deep, then deeper when a depth
       quota is owed (Pokémonteau ADR-0017 / ADR-0021).

Determinism comes from a single per-day randomness source, a stable ``hashlib``
hash of the ISO date. Given the same pool and the same already-scheduled rows,
filling the same dates reproduces the same selection.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable, Mapping, Optional, Sequence

from pymanteau.puzzles.levers import Levers, lever_distance


@dataclass(frozen=True)
class DepthQuota:
    """A day must be at least ``depth`` deep if none of the previous
    ``max_gap_days - 1`` days was (so the gap between such days is at most
    ``max_gap_days``)."""

    depth: int
    max_gap_days: int


@dataclass(frozen=True)
class TreatRule:
    """Seams at least ``depth`` deep are treats: never two within ``spacing_days``."""

    depth: int
    spacing_days: int


@dataclass(frozen=True)
class ScheduleSettings:
    """A site's selection knobs. The defaults suit a small corpus; Pokémonteau's
    are ``POKEMONTEAU_SETTINGS``."""

    depth_floor: int = 1
    quotas: tuple[DepthQuota, ...] = ()
    treat: Optional[TreatRule] = None
    cooldown_days: int = 4
    n_bands: int = 1

    @property
    def lookback_days(self) -> int:
        """How far back the quota and treat rules look at the calendar."""
        spans = [q.max_gap_days for q in self.quotas]
        if self.treat:
            spans.append(self.treat.spacing_days)
        return max(spans, default=0)


#: Pokémonteau's settings (ADR-0009, ADR-0017, ADR-0021): floor 2, a depth-2
#: seam at least every 3 days, depth-3 weekly, depth-4+ treats at most monthly.
POKEMONTEAU_SETTINGS = ScheduleSettings(
    depth_floor=2,
    quotas=(DepthQuota(2, 3), DepthQuota(3, 7)),
    treat=TreatRule(4, 28),
    cooldown_days=4,
    n_bands=7,
)


@dataclass(frozen=True)
class SeedProfile:
    """What a seed entry contributes to a day: its lever target, and the splice
    type it asks for."""

    targets: Levers
    splice_type: str = "standard"


@dataclass(frozen=True)
class Candidate:
    """One eligible pool row, projected to what selection needs.

    ``served`` is true when the schedule already consumed this candidate on some
    date: spent, never re-served.
    """

    pool_id: int
    left_source: str
    right_source: str
    splice_point: str
    canonical_spelling: str
    splice_type: str
    band: int
    levers: Levers
    served: bool = False
    seam_depth: int = 1


@dataclass(frozen=True)
class DaySelection:
    """The puzzle chosen for one calendar day, plus why it was chosen."""

    puzzle_date: date
    candidate: Candidate
    seed: Optional[str]  # None when the target came from the date hash
    splice_type_requested: str
    # True when no candidate of the requested splice type survived the day's
    # filters, so selection fell back to the rest of the band.
    splice_type_fallback: bool
    # The minimum seam depth the day required (floor or quota), and whether no
    # candidate could meet it so the day fell back.
    required_depth: int = 1
    depth_fallback: bool = False


def _date_hash(d: date) -> int:
    """A process-stable hash of a date — the single per-day randomness source.
    (The builtin ``hash`` is salted per run and must not be used here.)"""
    return int(hashlib.sha256(d.isoformat().encode("utf-8")).hexdigest(), 16)


def hash_targets(d: date) -> Levers:
    """A day's lever target from the date alone: four independent slices of the
    date hash, each scaled to ``[0, 1]``. For corpora without seed profiles."""
    digest = hashlib.sha256(f"levers:{d.isoformat()}".encode("utf-8")).digest()
    parts = [int.from_bytes(digest[i * 4 : i * 4 + 4], "big") / 0xFFFFFFFF for i in range(4)]
    return Levers(*parts)


def band_for_weekday(d: date, n_bands: int) -> int:
    """Map a date's weekday to its band: Monday lowest, Sunday highest. Fewer
    than seven bands clamp the tail weekdays into the top band."""
    return min(d.weekday(), n_bands - 1)


def _band_seed_population(
    candidates: Iterable[Candidate], profiles: Mapping[str, SeedProfile]
) -> dict[int, list[str]]:
    """Per band, the sorted distinct sources that have a seed profile.

    Built over *all* candidates regardless of cooldown or served state, so the
    seed pick stays a pure function of the date and the pool — it doesn't drift
    as the pool is consumed.
    """
    by_band: dict[int, set[str]] = defaultdict(set)
    for c in candidates:
        for name in (c.left_source, c.right_source):
            if name in profiles:
                by_band[c.band].add(name)
    return {band: sorted(names) for band, names in by_band.items()}


def seed_for_band(d: date, band_population: Sequence[str]) -> Optional[str]:
    """Deterministically pick the day's seed entry from its band's population."""
    if not band_population:
        return None
    return band_population[_date_hash(d) % len(band_population)]


def cooldown_blocked(
    name: str, target_date: date, usage: Mapping[str, Sequence[date]], cooldown_days: int
) -> bool:
    """True if ``name`` was a source on some day N with
    ``1 <= target - N <= cooldown_days``."""
    for used in usage.get(name, ()):
        if 1 <= (target_date - used).days <= cooldown_days:
            return True
    return False


def nearest_candidate(candidates: Sequence[Candidate], targets: Levers) -> Optional[Candidate]:
    """The candidate whose lever vector is closest to ``targets``; ties break on
    ``pool_id`` so the choice doesn't depend on load order."""
    best: Optional[tuple[tuple[float, int], Candidate]] = None
    for c in candidates:
        key = (lever_distance(c.levers, targets), c.pool_id)
        if best is None or key < best[0]:
            best = (key, c)
    return best[1] if best else None


def required_depth(d: date, depth_by_date: Mapping[date, int], quotas: Sequence[DepthQuota]) -> int:
    """The minimum seam depth the quotas require on ``d``, given what the
    preceding days hold (1 = nothing owed). The deepest owed quota wins."""
    for quota in sorted(quotas, key=lambda q: -q.depth):
        recent = any(
            depth_by_date.get(d - timedelta(days=k), 0) >= quota.depth
            for k in range(1, quota.max_gap_days)
        )
        if not recent:
            return quota.depth
    return 1


def treat_allowed(d: date, depth_by_date: Mapping[date, int], treat: Optional[TreatRule]) -> bool:
    """True if no treat-deep seam sits within the spacing window before ``d``."""
    if treat is None:
        return True
    return not any(
        depth_by_date.get(d - timedelta(days=k), 0) >= treat.depth
        for k in range(1, treat.spacing_days)
    )


def select_for_dates(
    dates: Sequence[date],
    candidates: Sequence[Candidate],
    profiles: Optional[Mapping[str, SeedProfile]] = None,
    *,
    settings: ScheduleSettings = ScheduleSettings(),
    prior_usage: Optional[Mapping[str, Sequence[date]]] = None,
    prior_depths: Optional[Mapping[date, int]] = None,
) -> list[DaySelection]:
    """Select one puzzle for each of ``dates``, in date order.

    ``candidates`` is every eligible pool row (served or not). ``profiles`` maps
    entry id -> ``SeedProfile``; without one for the day's band, the target comes
    from the date hash. ``prior_usage`` (id -> dates used) seeds the cooldown from
    rows already on the schedule, and ``prior_depths`` (date -> seam depth) lets
    the quotas see the days around the ones being filled. Dates with no
    selectable candidate are skipped (the caller logs them).

    Each day narrows to the deepest owed level that has candidates: the quota's
    depth, then the floor, then anything — so a day never goes unfilled for want
    of depth.
    """
    profiles = profiles or {}
    usage: dict[str, list[date]] = defaultdict(list)
    for name, used_dates in (prior_usage or {}).items():
        usage[name].extend(used_dates)
    depth_by_date: dict[date, int] = dict(prior_depths or {})

    band_population = _band_seed_population(candidates, profiles)
    consumed: set[int] = set()
    selections: list[DaySelection] = []

    for d in sorted(dates):
        band = band_for_weekday(d, settings.n_bands)
        seed = seed_for_band(d, band_population.get(band, ()))
        if seed is not None:
            targets, requested_type = profiles[seed].targets, profiles[seed].splice_type
        else:
            targets, requested_type = hash_targets(d), "standard"

        in_band = [
            c
            for c in candidates
            if c.band == band
            and not c.served
            and c.pool_id not in consumed
            and not cooldown_blocked(c.left_source, d, usage, settings.cooldown_days)
            and not cooldown_blocked(c.right_source, d, usage, settings.cooldown_days)
        ]
        if not treat_allowed(d, depth_by_date, settings.treat):
            in_band = [c for c in in_band if c.seam_depth < settings.treat.depth]
        if not in_band:
            continue

        need = max(settings.depth_floor, required_depth(d, depth_by_date, settings.quotas))
        for level in sorted({need, settings.depth_floor}, reverse=True):
            deep_enough = [c for c in in_band if c.seam_depth >= level]
            if deep_enough:
                in_band = deep_enough
                break
        depth_fallback = need > 1 and min(c.seam_depth for c in in_band) < need

        typed = [c for c in in_band if c.splice_type == requested_type]
        fallback = not typed
        chosen = nearest_candidate(in_band if fallback else typed, targets)
        if chosen is None:
            continue

        consumed.add(chosen.pool_id)
        depth_by_date[d] = chosen.seam_depth
        usage[chosen.left_source].append(d)
        usage[chosen.right_source].append(d)
        selections.append(
            DaySelection(
                puzzle_date=d,
                candidate=chosen,
                seed=seed,
                splice_type_requested=requested_type,
                splice_type_fallback=fallback,
                required_depth=need,
                depth_fallback=depth_fallback,
            )
        )
    return selections


# --- Calendar helpers -----------------------------------------------------------


def last_of_next_month(d: date) -> date:
    """The last day of the month *after* ``d``'s month — the schedule's fill
    horizon. E.g. 2026-06-20 -> 2026-07-31."""
    year, month = d.year, d.month + 2
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, 1) - timedelta(days=1)


def puzzle_number(d: date, epoch: date) -> int:
    """The 1-based puzzle number for a date (puzzle #1 is the site's epoch).
    Numbers derive from dates, so they never shift."""
    return (d - epoch).days + 1


def date_for_number(n: int, epoch: date) -> date:
    """The date a puzzle number maps to (inverse of ``puzzle_number``)."""
    return epoch + timedelta(days=int(n) - 1)
