"""Phoneme snapshots and g2p pronunciation with a corpus lexicon."""
import pytest

from pymanteau.linguistics.pronunciation import load_phonemes, pronounce, write_phonemes


def test_snapshot_round_trip_is_sorted_one_entry_per_line(tmp_path):
    path = tmp_path / "phonemes.json"
    write_phonemes({"vaporeon": ["V", "EY1"], "eevee": ["IY1", "V", "IY0"]}, path)
    lines = path.read_text().splitlines()
    assert lines[1].startswith('  "eevee"') and lines[2].startswith('  "vaporeon"')
    assert load_phonemes(path) == {"eevee": ("IY1", "V", "IY0"), "vaporeon": ("V", "EY1")}


def test_lexicon_corrections_override_the_neural_guess():
    pytest.importorskip("g2p_en")
    fixed = ["CH", "AA1", "R", "M", "AE0", "N", "D", "ER0"]
    out = pronounce({"charmander": "Charmander"}, {"charmander": [fixed]})
    assert out == {"charmander": fixed}
