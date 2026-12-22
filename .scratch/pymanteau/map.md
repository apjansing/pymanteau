# Map: one engine, many name-blending sites

Effort dir: `.scratch/pymanteau/`
Charted: 2026-12-22
Plan of record: the vault note `pymanteau/pymanteau + palmanteau.md` (2026-12-16).

## Destination

**palmanteau runs locally under `docker compose`** on the pymanteau engine: the pool generates from committed PalDB data, the schedule fills, and a day is playable in a browser. **Pokémonteau generates its pool through pymanteau** and reproduces its live pool, which proves the extraction. Deploying palmanteau is out of scope (the domain isn't worth buying for ~7 months of depth-2 puzzles).

Then: a write-up of what a movies site needs (genre groups, several puzzles a day).

## Notes

- **An exercise in a second domain.** Much of this exists in Pokémonteau; the point is to find what a second corpus forces to change.
- **Storage-free core, SQLite by default** (ADR-0002). No graph database anywhere.
- **Copy, don't move.** Pokémonteau keeps working throughout; it adopts pymanteau one layer at a time, generation first.
- Read `CONTEXT.md` and `docs/adr/` first. Rules inherited from Pokémonteau cite its ADRs by number ("Pokémonteau ADR-0017").

## Frontier (in order)

1. [Extract the linguistics layer](./issues/01-extract-linguistics.md) — built 2026-12-22.
2. [Corpus interface, pool generation, runway report](./issues/02-corpus-and-pool.md) — built 2026-12-22, parity with Pokémonteau.
3. [Day selection with per-site settings](./issues/03-selection.md) — built 2026-12-22, parity with Pokémonteau.
4. [SQLite store and schedule operations](./issues/04-store-and-schedule.md) — built 2026-12-22.
5. [Serving: economy, grading, hints, API](./issues/05-serving.md) — built 2026-12-22.
6. [Themed frontend](./issues/06-frontend.md) — built 2026-12-22.
7. [Pokémonteau generates through pymanteau](./issues/07-pokemonteau-adopts.md) — built 2026-12-22, pokemonteau#19, full parity.
8. [palmanteau, locally](./issues/08-palmanteau.md) — built 2026-12-22, runs under `docker compose`.
9. [Movies: what it would take](./issues/09-movies.md) — written 2026-12-22; waiting on the user.
