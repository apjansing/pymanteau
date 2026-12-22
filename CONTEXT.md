# pymanteau

pymanteau is the engine behind daily name-blending puzzle sites. A **site** supplies a **corpus** of names (Pokémon, Pals, movies...), and the engine splices pairs of them at a shared sound, grades every blend, and schedules one a day. Players guess the blended word and the two names it came from, buying hints from a point bank. Extracted from Pokémonteau; where a rule came from one of its decisions, the docstring cites "Pokémonteau ADR-NNNN".

## Language

### Names and sounds

**Corpus**:
The set of names a site blends, plus what the engine needs to know about each: pronunciation, hints, and optional difficulty and lever data. A site provides it through the corpus interface.

**Entry**:
One item in a corpus: a Pokémon, a Pal, a film. Has a stable **id** (lowercase slug, the key everything else uses) and a display **name**.
_Avoid_: record, item, species (Pokémon-specific).

**Variant**:
An alternate version of an entry that shares its spoken name: Pokémon formes (*Alolan Exeggutor*), Palworld's element variants (*Foxparks Cryst*). Never a source: its extra word isn't part of the blend, and the answer would be unguessable (Pokémonteau ADR-0014).
_Avoid_: forme, form (Pokémon-only words).

**Lexicon**:
A corpus's hand-curated pronunciation corrections, in cmudict form, layered over g2p's neural guesses for invented names. Built once into the corpus's **phoneme snapshot** (`id -> phonemes`), which is what generation reads.

**Phoneme chain**:
The bigram Markov chain over ARPAbet phonemes, trained on plain-text English and shipped with the package (`phoneme_chain.json`). Corpus-independent.
_Avoid_: Markov model, transition graph.

### Blends

**Manteau**:
The blended word: two entries' names spliced where they share a phoneme, so the seam disappears. Each site brands it (a *Pokémonteau*, a *palmanteau*); the engine calls it a manteau.
_Avoid_: portmanteau (the general linguistic concept), blend (fine in prose, but not as a type name), mashup.

**Source**:
An entry whose name contributes to a manteau. A manteau has a **left source** and a **right source**; order matters, because many pairs only splice one way.
_Avoid_: parent, ingredient.

**Splice point**:
The shared phoneme (stress collapsed) where the two sources meet. The hinge.

**Standard splice**:
The default rule: keep the right source whole, trim the left so it ends on the right source's first phoneme. Eevee `[IY1 V IY0]` + Vaporeon `[V EY1 P ER0 IY0 N]` → `[IY1 V EY1 P ER0 IY0 N]`, *evaporeon*.

**Internal splice**:
Opt-in harder rule where the right source's head is trimmed too, so the hinge can sit inside both names.

**Degenerate candidate**:
A splice that reproduces one of its sources verbatim. Discarded at generation.

**Leading phoneme** / **phoneme containment**:
A name's first phoneme, and its set of distinct phonemes (both stress collapsed). A right source can follow a left only if its leading phoneme is in the left's containment (the **viable pair** rule).

**Seam depth**:
How many phonemes the two sources agree on running forward from the splice point. *evaporeon* is depth 1 (`V`); *charmarouge* is depth 3 (`AA R M`). The measure of how well the seam hides; the phoneme chain can't see it (Pokémonteau ADR-0017).
_Avoid_: overlap length (a whole-word set intersection, blind to the seam).

**Contribution balance**:
How evenly both sources survive in the manteau: the smaller unique share over the total. 0.5 is even; under 0.35 the candidate is **unbalanced** and rejected.

**Canonical spelling**:
The one agreed `[a-z]` spelling of a manteau, projected from its phonemes back through the sources' letters at generation time. Guesses are graded against it by strict equality.

**Ambiguous spelling**:
A canonical spelling more than one source pair produces. Never scheduled: each source guess would have several right answers.

### The pool and the calendar

**Puzzle pool**:
Every graded candidate manteau for a corpus, each **eligible**, **rejected** (with a reason), or **allowed** (a human cleared a false-positive rejection; sticky across regenerations). Generation enumerates every viable pair, so the pool is every puzzle there is.

**Content screen**:
A blocklist check on the canonical spelling. Terms already inside an official name are exempt: the site didn't coin them.

**Depth floor**:
The minimum seam depth a day's puzzle is drawn from while any candidate survives. The per-site supply knob: Pokémon at floor 2 keeps ~5.3k puzzles, Palworld needs floor 1.

**Depth quota**:
Optional per-site rationing of scarce deep seams (e.g. "depth ≥ 3 at least weekly", "depth 4+ at most monthly").

**Difficulty band**:
Optional. A quantile slice of the pool by a corpus's difficulty stat (Pokémon: base-stat total), mapped to weekdays from easiest (Monday) to hardest (Sunday). A corpus without a difficulty stat has one band.

**Levers**:
Four continuous `[0, 1]` measures per candidate (obscurity, cleverness, reveal-economy tightness, overlap length). Each day picks the candidate nearest that day's **lever target**.

**Seed entry**:
The entry whose lever profile sets a day's lever target, picked from the day's band by a hash of the date. A corpus without lever profiles gets targets from the date hash alone.

**Cooldown**:
An entry used as a source on day N can't be a source again on days N+1 through N+4.

**Schedule**:
The calendar of daily puzzles, one per UTC day, filled forward to the end of next month. Past days and **pinned overrides** are never rewritten.

**Runway**:
How long a corpus lasts without repeats at a given depth floor: eligible puzzles at or above the floor ÷ 365. The smallest band is the binding number.

### Play

**Guess target**:
One of three independently scored objectives: the left source, the right source, the manteau word. Source guesses are order-insensitive.

**Point bank**:
The player's running best-possible score. Each target starts with a value that erodes with that target's reveals and wrong guesses; a correct guess **locks in** what's left.

**Hint**:
A purchasable fact about a source (its type, its Paldeck entry, a silhouette). A corpus declares its **hint schema**: each hint's key, label, and price.

**Structural reveal**:
A purchasable fact about the manteau word: first or last letter. Its length is always shown free.

**Giveaway hint**:
A hint whose value identifies the answer outright. Never offered at any price.

**Site**:
One deployed game on the engine: a corpus plus branding (title, palette, attribution, disclaimer) and settings (depth floor, bands, cooldown, epoch date).

## Flagged ambiguities

- **Letters only**: manteaux and their inputs are `[a-z]`. Spaces, punctuation and symbols are dropped, never typed (*Mr. Mime* → `mrmime`).
- **id vs name**: the id is the stable key (`mr-mime`); the name is what players see and type (*Mr. Mime*). Source guesses are normalized and matched against ids.
