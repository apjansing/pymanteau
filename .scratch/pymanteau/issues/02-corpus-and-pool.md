# Corpus interface, pool generation, runway report

Type: task

The corpus interface is the seam between engine and site. Generation needs, per **entry**: id, display name, phonemes, an order number (obscurity proxy), an optional difficulty stat (bands), `is_variant`, and an optional count of revealable facts (reveal-economy lever).

## Scope

- `Entry` dataclass and the eligibility rule (has phonemes, not a variant, clean id).
- Port `pool.py` + `levers.py`: viable pairs → candidates → spelling → screens (content with the official-name exemption, ambiguous spelling, balance) → pool-relative levers → difficulty bands. Bands are skipped when no entry has a difficulty stat.
- Blocklist ships with the package; a site may extend it.
- `pymanteau runway`: depth histogram and years per depth floor (and per band).

## Done when

- Generating over a Pokémon-shaped corpus reproduces Pokémonteau's `generate_pool` output exactly (checked from the Pokémonteau side, ticket 07).
- `runway` reproduces the vault note's table for Pokémon.
