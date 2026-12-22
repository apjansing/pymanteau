# Movies: what it would take

Type: decision write-up

Questions from the user and a friend: break puzzles into genre groups (sci-fi, horror...) and maybe serve several a day. Multi-word titles need word-boundary splicing ("…Cuckoo's Nest" + "GoodFellas" → "…CuckoodFellas").

Write up what the engine would need, with a recommendation, after palmanteau is running.

## Findings (2026-12-22)

I fed nine titles through today's engine (g2p, `generate_pool`, default settings):

| Blend | Engine output | Problem |
|---|---|---|
| The Dark Knight + Night of the Living Dead | `thedarkknightofthelivingdead`, depth 3, **rejected: unbalanced** | The best mashup in the set is thrown out. Balance counts phonemes, so a long right title swamps the left. |
| One Flew Over the Cuckoo's Nest + The Dark Knight | `oneflewoverthedarkknight`, depth 2, eligible | The "seam" is the shared word *the*. Function words make cheap, meaningless seams. |
| GoodFellas + Se7en | `goodfellaseen` | g2p reads *Se7en* as "se-seven-en". |
| 2001: A Space Odyssey + Se7en | `aseen` | Digits break the letter-to-phoneme alignment, so the spellings come out as garbage. |
| (all) | no spaces anywhere | Spelling, grading and the letter boxes all assume one word. |

So movies need engine work in two independent pieces.

### 1. Multi-word titles (needed for any movie site)

- **Spelling keeps word boundaries.** The canonical spelling keeps spaces, and the shape becomes a list of word lengths (`[3, 4, 6, 2, 3, 6, 4]`). Grading still compares letters only.
- **Frontend.** The letter boxes become one row per word, wrapping. Typing skips the gaps between words.
- **Balance per word.** Measure what each title contributes in *words* (or relax the floor for multi-word entries), so *Dark Knight of the Living Dead* survives.
- **Stopword seams.** A seam that lies entirely within a function word (*the, of, a, and, in*) is not a seam: drop it, or count it as depth 0.
- **Leading articles.** When a title is the right source, its leading *The / A* is optional in the answer, or is stripped before splicing.
- **Digits.** Either exclude titles with numerals, or give them lexicon entries (*Se7en* → "seven"). Excluding is the cheap first move.

### 2. Tracks: several puzzles a day, grouped by genre

A *track* is a named, independently scheduled daily puzzle within one site. Pokémonteau and palmanteau each keep the single default track, so nothing changes for them.

- **The site declares tracks.** Each track has a key, a label, and a predicate over entry tags (e.g. `"horror" in entry.tags`). `Entry` gains `tags`.
- **One pool for the whole site.** A candidate belongs to a track when both of its sources pass the predicate. A track's supply is the pairs within its genre.
- **Store.** `daily` is keyed `(track, puzzle_date)` and sessions `(token, track, puzzle_date)`. Numbering is per track.
- **Selection.** Each track fills its own calendar with its own settings. The cooldown is shared across tracks, so one film doesn't headline two genres on the same day.
- **API and frontend.** Endpoints take `?track=`, and the frontend shows track tabs. Links and the archive are per track.

### Data

- **TMDB** (recommended). It is free for non-commercial use with a credit ("This product uses the TMDB API but is not endorsed or certified by TMDB"). It has genres, popularity (→ `order`, which drives obscurity), year, director, cast, tagline and runtime. It needs an API key.
- **IMDb datasets.** These are for personal, non-commercial use only. That's fine locally, but not for a public site.
- **Wikidata.** CC0, but genres are noisy and popularity is missing.

Hints: year or decade, genres (no use within a genre track), director, runtime, top-billed cast (screened, since the first name is often a giveaway), and the tagline as prose with the title redacted. No posters (copyright).

## Recommendation

Do the multi-word work first and measure before building tracks. With a TMDB snapshot of the ~2,000 most-voted films plus the multi-word changes, the runway report shows per-genre supply. A genre with less than a year of depth-2 supply isn't worth a track. Then build tracks: one daily puzzle per genre track (4–6 genres plus an "Any" track) is how "several a day" falls out.

Rough size: multi-word is a medium change across splice, spelling, pool, grading and the frontend. Tracks are medium-large across store, scheduler, web and frontend. The movies site itself is the size of palmanteau.

## Needs from the user

- A TMDB API key, kept beside `PALDB_API_KEY`.
- Corpus scope: how many films (by vote count), and whether to limit by language or year.
- Which genres become tracks, and whether "several a day" means one per genre (recommended) or several from one pool.
