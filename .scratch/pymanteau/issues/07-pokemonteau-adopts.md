# Pokémonteau generates through pymanteau

Type: task (in apjansing/pokemonteau)

Replace Pokémonteau's generation core with pymanteau: `pipeline.py` builds `Entry`s from `pokedex.json` and its phoneme snapshot and calls `pymanteau.pool.generate_pool`; Postgres I/O stays. Selection's pure core moves too if ticket 03 reaches parity. Serving stays in Pokémonteau for now.

## Done when

Regenerating with pymanteau produces the same rows as the current code (every candidate, spelling, grade and lever), and the test suite passes.
