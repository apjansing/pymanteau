"""Hints: purchasable facts about a source, declared by each corpus.

A corpus describes its hints with a **schema** (``HintSpec``: key, label, price,
kind, card section) and resolves a source's values with a **provider**. The
engine only asks two things of a provider: ``schema`` and ``values(entry_id)``,
with giveaways already removed. Images (a silhouette, post-solve artwork) are
optional via ``image(entry_id, kind)``.

``TableHints`` is a ready-made provider over a plain ``id -> {key: value}``
table, with the generic giveaway rule: a value shared by at most
``giveaway_max`` entries (or families, when the corpus groups entries into
families) names the answer, so it is never offered (Pokémonteau ADR-0018).
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional, Protocol, Sequence

#: Hint kinds the frontend knows how to draw.
KINDS = ("text", "list", "prose", "image")
#: Image kinds: a silhouette is a purchasable hint; art shows once a source closes.
IMAGE_KINDS = ("silhouette", "art")


@dataclass(frozen=True)
class HintSpec:
    key: str
    label: str
    cost: int
    kind: str = "text"  # text | list | prose | image
    section: str = ""  # card grouping for text/list hints ("Looks", "Work"...)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"hint {self.key!r}: kind must be one of {KINDS}")

    def as_dict(self) -> dict:
        return {"key": self.key, "label": self.label, "cost": self.cost, "kind": self.kind, "section": self.section}


class HintProvider(Protocol):
    schema: Sequence[HintSpec]

    def values(self, entry_id: str) -> Mapping[str, object]:
        """Every hint value a player may buy for ``entry_id``, giveaways removed.
        An image hint's value is ``True`` when the image exists."""

    def image(self, entry_id: str, kind: str) -> Optional[Path]:
        """The file for an image kind (``silhouette`` / ``art``), or ``None``."""


def _key(value):
    return frozenset(value) if isinstance(value, (list, tuple)) else value


class TableHints:
    """A provider over ``id -> {hint key: value}``.

    Text and list values are screened for giveaways across the ``answer_space``
    (default: every id in the table). Prose and image hints pass through: prose
    is redacted at ingest (see ``redact``), and an image's narrowing can't be
    measured by value.
    """

    def __init__(
        self,
        schema: Sequence[HintSpec],
        table: Mapping[str, Mapping[str, object]],
        *,
        answer_space: Optional[Sequence[str]] = None,
        family: Optional[Mapping[str, str]] = None,
        giveaway_max: int = 1,
        images: Optional[Callable[[str, str], Optional[Path]]] = None,
    ):
        self.schema = tuple(schema)
        self._table = table
        self._images = images
        self._giveaway_max = giveaway_max
        space = list(answer_space if answer_space is not None else table)
        family = family or {}
        screened = {s.key for s in self.schema if s.kind in ("text", "list")}
        holders: dict = defaultdict(set)
        for entry_id in space:
            for key, value in (table.get(entry_id) or {}).items():
                if key in screened and value not in (None, "", [], ()):
                    holders[(key, _key(value))].add(family.get(entry_id, entry_id))
        self._holders = holders

    def narrowing(self, key: str, value) -> int:
        """How many entries (or families) share ``value`` for ``key``."""
        return len(self._holders.get((key, _key(value)), ()))

    def values(self, entry_id: str) -> dict:
        row = self._table.get(entry_id) or {}
        out: dict = {}
        for spec in self.schema:
            if spec.kind == "image":
                if self.image(entry_id, spec.key):
                    out[spec.key] = True
                continue
            value = row.get(spec.key)
            if value in (None, "", [], ()):
                continue
            if spec.kind in ("text", "list") and self.narrowing(spec.key, value) <= self._giveaway_max:
                continue  # names the answer: never offered
            out[spec.key] = value
        return out

    def image(self, entry_id: str, kind: str) -> Optional[Path]:
        return self._images(entry_id, kind) if self._images else None


def image_files(root, *, silhouette_ext: str = ".png", art_ext: str = ".webp"):
    """An ``images`` callable over ``<root>/silhouette/<id>.png`` and
    ``<root>/art/<id>.webp``. Ids with a path separator or a leading dot are
    refused, so a request can't escape ``root``."""
    root = Path(root)
    ext = {"silhouette": silhouette_ext, "art": art_ext}

    def lookup(entry_id: str, kind: str) -> Optional[Path]:
        if kind not in ext or not entry_id or "/" in entry_id or entry_id.startswith("."):
            return None
        path = root / kind / f"{entry_id}{ext[kind]}"
        return path if path.is_file() else None

    return lookup


def redact(text: str, names: Sequence[str], mask: str = "___") -> str:
    """Mask every occurrence of the entry's own names in a prose hint (a Paldeck
    or Pokédex entry tends to name its subject). Case-insensitive, on word
    boundaries, longest name first; possessives keep their ``'s``."""
    for name in sorted({n for n in names if n}, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b", mask, text, flags=re.IGNORECASE)
    return text
