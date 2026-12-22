"""How every entry's name sounds: a committed phoneme snapshot per corpus.

Pool generation reads each source's stress-bearing ARPAbet sequence from a
snapshot file (``id -> phonemes``), so it needs no neural model at generation or
serving time. A site builds that snapshot with ``pronounce``: g2p_en's neural
prediction for every name, with the corpus's hand-curated **lexicon** of
corrections on top. g2p_en is deterministic, so rebuilding reproduces the
snapshot exactly; a diff after a rebuild means a new entry or a new correction,
and is worth reading.

``pronounce`` needs the optional ``pronounce`` extra (``g2p_en``); loading and
writing snapshots do not.
"""
from __future__ import annotations

import json
from typing import Mapping, Optional

#: A pronunciation lexicon in cmudict form: ``word -> [variant, ...]``, each
#: variant a list of ARPAbet phonemes. Keys are lowercase words as g2p sees them.
Lexicon = Mapping[str, list[list[str]]]


def load_phonemes(path) -> dict[str, tuple[str, ...]]:
    """``id -> phoneme sequence`` from a committed snapshot."""
    with open(path, encoding="utf-8") as handle:
        return {key: tuple(seq) for key, seq in json.load(handle).items()}


def write_phonemes(phonemes: Mapping[str, list[str]], path) -> None:
    """Write a snapshot one entry per line, sorted, so a rebuild diffs cleanly."""
    lines = [f"  {json.dumps(key)}: {json.dumps(list(phonemes[key]))}" for key in sorted(phonemes)]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("{\n" + ",\n".join(lines) + "\n}\n")


def pronounce(names: Mapping[str, str], lexicon: Optional[Lexicon] = None) -> dict[str, list[str]]:
    """Phoneme sequences for ``id -> display name``, via g2p_en.

    The neural prediction for each id is injected into g2p's dictionary, the
    ``lexicon`` corrections override it, and the display name is then parsed with
    non-phoneme tokens (spaces, punctuation) dropped. Names that yield no
    phonemes are left out.

    Lexicon keys must match what g2p looks up: the lowercase words of the display
    name. For one-word names that is the id when ids are lowercase names.
    """
    from pymanteau.linguistics.lexicon_generator import LexiconGenerator
    from pymanteau.linguistics.phonetic_parser import PhoneticParser

    parser = PhoneticParser()
    parser.g2p.cmu.update(LexiconGenerator(parser.g2p).generate(names))
    parser.g2p.cmu.update(lexicon or {})  # corrections win
    inventory = set(parser.get_phonemes())

    out: dict[str, list[str]] = {}
    for key, display in names.items():
        sequence = [t for t in parser.parse(display.lower()) if t in inventory]
        if sequence:
            out[key] = sequence
    return out
