"""A site: one game on the engine — a corpus plus its settings and branding.

A site package builds one ``Site`` and points the command line at it
(``pymanteau --site palmanteau.site:SITE fill``). Loaders are callables so
importing a site is cheap; nothing is read until a command needs it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from typing import Callable, Mapping, Optional

from pymanteau.corpus import Entry
from pymanteau.puzzles.schedule import ScheduleSettings, SeedProfile


@dataclass(frozen=True)
class Branding:
    """What the frontend shows. ``word_label`` names the blend (a "Pokémonteau",
    a "palmanteau"); ``source_label`` names an entry ("Pokémon", "Pal") and
    ``source_plural`` its plural, which defaults to ``source_label + "s"`` — set it
    for words like "Pokémon" that don't take an s."""

    title: str
    word_label: str
    source_label: str
    tagline: str = ""
    palette: Mapping[str, str] = field(default_factory=dict)  # CSS custom properties
    attribution: Optional[tuple[str, str]] = None  # (text, url), shown wherever data appears
    disclaimer: str = ""
    source_plural: str = ""

    @property
    def sources(self) -> str:
        return self.source_plural or f"{self.source_label}s"


@dataclass
class Site:
    slug: str
    branding: Branding
    load_entries: Callable[[], Mapping[str, Entry]]
    epoch: date
    settings: ScheduleSettings = ScheduleSettings()
    load_profiles: Optional[Callable[[], Mapping[str, SeedProfile]]] = None
    hints: Optional[object] = None  # a HintProvider (pymanteau.hints); None = no source hints
    extra_blocklist: tuple[str, ...] = ()
    db_path: Optional[str] = None  # default: $PYMANTEAU_DB or ./data/<slug>.sqlite3

    @cached_property
    def entries(self) -> Mapping[str, Entry]:
        return self.load_entries()

    @cached_property
    def profiles(self) -> Mapping[str, SeedProfile]:
        return self.load_profiles() if self.load_profiles else {}

    @property
    def database(self) -> str:
        return self.db_path or os.getenv("PYMANTEAU_DB") or os.path.join("data", f"{self.slug}.sqlite3")
