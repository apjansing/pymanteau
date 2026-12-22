# A corpus is a set of plain `Entry` values; optional fields switch features on

Pool generation needs very little from a corpus. Pokémonteau's version read a `SourceFacts` with a dex number, a base-stat total and a "dex field count", and its eligibility rule checked Pokémon-specific data artifacts (a bogus `-69` dex number, cosmetic formes with no stats).

**An `Entry` carries:**
- `id` (the stable key) and `name` (display name; the spelling source and what players type);
- `phonemes`, from the corpus's committed phoneme snapshot;
- `is_variant`, so formes and element variants are never sources.

**Optional fields that switch engine features on:**
- `order`: an obscurity proxy (dex number, release order). Without it the obscurity lever is neutral.
- `difficulty`: a stat to band puzzles by weekday. Bands are off unless the site asks for more than one.
- `fact_count`: the reveal-economy lever's input.

**The corpus decides what exists.** The engine's eligibility rule is generic (pronounceable, not a variant, clean id). Filtering a dataset's junk rows is the site's job when it builds entries, which keeps Pokémon's quirks out of the engine.

**Proven by parity.** Over the full Pokédex (2026-12-22), pymanteau's `generate_pool` reproduced Pokémonteau's output exactly: 196,585 rows, every spelling, grade, lever and band, with spelling taken from ids or from display names.

Hints, branding and the seed's lever profile are not part of `Entry`; they arrive with serving and selection.
