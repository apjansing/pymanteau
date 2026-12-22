# Day selection with per-site settings

Type: task
Status: built 2026-12-22 (branch `selection`)

Port `schedule.py`'s pure core. Make per-site what was a Pokémon constant: depth floor, depth quotas (Palworld's 19 depth-3 seams can't support a weekly slot), cooldown days, number of bands, epoch date.

**Seed without stats.** Pokémon projects the seed's base stats onto lever targets. A corpus may supply a lever profile per entry; without one, the day's target comes from the date hash.

## Done when

Over Pokémon-shaped inputs and Pokémonteau's settings, selection picks the same puzzles as Pokémonteau for the same dates.

## Built

- `pymanteau.puzzles.schedule`: `ScheduleSettings` (depth floor, `DepthQuota`s, a `TreatRule`, cooldown, bands) with `POKEMONTEAU_SETTINGS`; `SeedProfile` (lever target + requested splice type); `hash_targets` for corpora without profiles.
- **Parity:** over Pokémon's 99,740 eligible candidates and 180 days from an empty calendar, both selectors chose identical puzzles, seeds, depth and splice-type fallbacks.
- Puzzle numbering takes the site's epoch instead of a module constant.
