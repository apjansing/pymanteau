"""What the engine needs to know about each entry of a corpus.

A site turns its own data (a Pokédex, a PalDB snapshot, a film list) into
``Entry`` values; everything downstream — pool generation, selection, serving —
reads only these. Hints and branding are supplied separately (see ``site``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

#: A clean entry id: lowercase letters and digits, single hyphens between runs
#: (``charizard``, ``ho-oh``, ``porygon2``). Anything else is a data artifact.
CLEAN_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Entry:
    """One corpus entry, as the engine sees it.

    ``id`` is the stable key everything uses; ``name`` is the display name players
    see and type, and the spelling source for blends. ``phonemes`` comes from the
    corpus's phoneme snapshot (empty if the name couldn't be pronounced).

    Optional data switches engine features on:
    - ``order``: a number where higher means more obscure (dex number, release
      order). Drives the obscurity lever; without it the lever is neutral.
    - ``difficulty``: a stat to band puzzles by (Pokémon base-stat total). Only
      used when the site asks for more than one band.
    - ``fact_count``: how many revealable facts the entry exposes (the
      reveal-economy lever).
    """

    id: str
    name: str
    phonemes: tuple[str, ...]
    order: Optional[float] = None
    difficulty: Optional[float] = None
    is_variant: bool = False
    fact_count: int = 0


def is_eligible(entry: Entry) -> bool:
    """True if an entry may be a puzzle source: it can be pronounced, it is not a
    variant (Pokémonteau ADR-0014), and its id is clean."""
    return bool(entry.phonemes) and not entry.is_variant and bool(CLEAN_ID.match(entry.id or ""))


def by_id(entries: Iterable[Entry]) -> dict[str, Entry]:
    """Index entries by id; a duplicate id is a corpus bug, so it raises."""
    out: dict[str, Entry] = {}
    for entry in entries:
        if entry.id in out:
            raise ValueError(f"duplicate entry id {entry.id!r}")
        out[entry.id] = entry
    return out
