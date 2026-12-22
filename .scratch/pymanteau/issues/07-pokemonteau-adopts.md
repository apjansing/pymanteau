# Pokémonteau generates through pymanteau

Type: task (in apjansing/pokemonteau)

Replace Pokémonteau's generation core with pymanteau: `pipeline.py` builds `Entry`s from `pokedex.json` and its phoneme snapshot and calls `pymanteau.pool.generate_pool`; Postgres I/O stays. Selection's pure core moves too if ticket 03 reaches parity. Serving stays in Pokémonteau for now.

## Done when

Regenerating with pymanteau produces the same rows as the current code (every candidate, spelling, grade and lever), and the test suite passes.

## Built

apjansing/pokemonteau#19 (Pokémonteau ADR-0022).

- `backend/puzzles/pool.py`, `levers.py` and `schedule.py` became adapters over `pymanteau.puzzles`. They keep the same public names, so the pipeline, scheduler, scripts and tests are unchanged.
- Selection moved too, and `pipeline.py` uses pymanteau's pair finder and seam scorer.
- **Parity:** the full Pokédex gives 196,585 rows, identical in every field. 180 days of selection give identical picks, seeds and fallbacks. `tests/test_pymanteau_parity.py` pins Gen 1's pool and 60 days of picks to digests from the old code. Suite: 284 passed, 3 skipped.
- pymanteau is pinned to a commit. Re-pin to `main` or a tag once this repo's PRs merge.
- One behaviour change: when a band has no seed, pymanteau takes the date-hash target where the old loop skipped the day. Every band has seeds, so nothing moves today.
- Not fixed (they're in Pokémonteau's Postgres I/O, noted on the PR): `allowed` rows are never served, and a human `rejected` decision isn't sticky through regeneration.
- `POKEMONTEAU_SETTINGS` in `pymanteau.puzzles.schedule` is now unused, because Pokémonteau builds its own settings from its constants. It can go.
