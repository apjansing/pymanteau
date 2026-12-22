"""Runway: how long a pool lasts without repeats, per depth floor.

Every eligible puzzle is served once, so years of runway at a floor is the number
of eligible puzzles at least that deep ÷ 365. With difficulty bands, each weekday
draws from its own band, so the smallest band is the binding number: it runs out
after (its size ÷ 52) years.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Sequence

SERVABLE = ("eligible", "allowed")


@dataclass(frozen=True)
class FloorRunway:
    floor: int
    puzzles: int
    years: float  # one puzzle a day, all bands pooled
    smallest_band: int  # puzzles in the thinnest band (= puzzles with one band)
    band_years: float  # years until the thinnest band runs out


def runway(rows: Iterable, floors: Sequence[int] = (1, 2, 3, 4)) -> tuple[Counter, list[FloorRunway]]:
    """``(depth histogram, runway per floor)`` over a pool's servable rows.

    ``rows`` need ``pool_status``, ``seam_depth`` and ``band`` attributes
    (``PoolRow`` or a stored row).
    """
    servable = [r for r in rows if r.pool_status in SERVABLE]
    depths = Counter(r.seam_depth or 1 for r in servable)
    bands = sorted({r.band for r in servable if r.band is not None})
    out = []
    for floor in floors:
        deep = [r for r in servable if (r.seam_depth or 1) >= floor]
        per_band = Counter(r.band for r in deep)
        smallest = min((per_band.get(b, 0) for b in bands), default=0)
        weeks_per_year = 52 if len(bands) > 1 else 365
        out.append(
            FloorRunway(
                floor=floor,
                puzzles=len(deep),
                years=len(deep) / 365,
                smallest_band=smallest,
                band_years=smallest / weeks_per_year,
            )
        )
    return depths, out


def _span(years: float) -> str:
    if years >= 2:
        return f"~{years:.1f} years"
    if years * 12 >= 2:
        return f"~{years * 12:.0f} months"
    return f"~{years * 52:.0f} weeks"


def format_runway(depths: Counter, floors: list[FloorRunway]) -> str:
    """A Markdown report: the depth histogram, then runway per floor."""
    lines = ["Seam depth of servable puzzles:", ""]
    lines += [f"- depth {d}: {n:,}" for d, n in sorted(depths.items())]
    lines += ["", "| Depth ≥ | Puzzles | Runway | Thinnest band | Band runway |", "|---|---|---|---|---|"]
    for f in floors:
        lines.append(
            f"| {f.floor} | {f.puzzles:,} | {_span(f.years)} | {f.smallest_band:,} | {_span(f.band_years)} |"
        )
    return "\n".join(lines)
