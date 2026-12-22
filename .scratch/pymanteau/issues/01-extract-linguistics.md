# Extract the linguistics layer

Type: task
Status: built 2026-12-22

Copy Pokémonteau's `backend/linguistics/` (at `012ebd0`) into `pymanteau.linguistics` with its tests: stress collapsing and viable pairs, standard/internal splicing, canonical spelling, seam depth and balance, the seam scorer, the phoneme chain and its snapshot, and g2p pronunciation.

## Changes from Pokémonteau

- `pronounce(names, lexicon)` takes the corpus's lexicon instead of importing `POKEMON_LEXICON`; snapshot load/write take a path.
- `g2p_en` is an optional extra (`pymanteau[pronounce]`): only rebuilding a phoneme snapshot needs it.
- Docstrings say *manteau* and *source*; Pokémon names stay as test fixtures.

## Done when

`uv run pytest` passes with the copied tests.
