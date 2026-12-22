# Corpus interface, pool generation, runway report

Type: task
Status: built 2026-12-22 (branch `corpus-and-pool`, ADR-0003)

The corpus interface is the seam between engine and site. Generation needs, per **entry**: id, display name, phonemes, an order number (obscurity proxy), an optional difficulty stat (bands), `is_variant`, and an optional count of revealable facts (reveal-economy lever).

## Scope

- `Entry` dataclass and the eligibility rule (has phonemes, not a variant, clean id).
- Port `pool.py` + `levers.py`: viable pairs → candidates → spelling → screens (content with the official-name exemption, ambiguous spelling, balance) → pool-relative levers → difficulty bands. Bands are skipped when no entry has a difficulty stat.
- Blocklist ships with the package; a site may extend it.
- `pymanteau runway`: depth histogram and years per depth floor (and per band).

## Done when

- Generating over a Pokémon-shaped corpus reproduces Pokémonteau's `generate_pool` output exactly (checked from the Pokémonteau side, ticket 07).
- `runway` reproduces the vault note's table for Pokémon.

## Built

- `pymanteau.corpus.Entry` + `is_eligible`; `pymanteau.puzzles.{pool,levers,runway}`; the blocklist ships as package data.
- **Parity:** over the full Pokédex, pymanteau reproduced Pokémonteau's 196,585 rows exactly (99,740 eligible), spelling from ids or display names. Checked with a throwaway script run in Pokémonteau's environment; ticket 07 makes it a test there.
- **Runway over Pokémon:** depth ≥ 1: 99,740 (~273 years) · ≥ 2: 5,363 (~14.7 years; thinnest band 655, ~12.6 years) · ≥ 3: 441 (~14 months) · ≥ 4: 44 (~6 weeks).
- Pokémon's stat-to-lever mapping stays in Pokémonteau; pymanteau keeps the generic lever math and a `normalize_vectors` helper.
- The `runway` command line arrives with the store (ticket 04), which gives it a pool to read.
