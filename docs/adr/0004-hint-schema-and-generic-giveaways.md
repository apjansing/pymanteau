# Hints are a per-site schema; giveaways are screened by value sharing

Pokémonteau hard-codes its hints: a tuple of field keys in the economy, prices in a dict, labels and card sections in the React app, and a giveaway screen built on evolution families and an ability ladder (Pokémonteau ADR-0018). A second corpus has different facts (a Pal's elements, work suitability, partner skill).

**A site declares a hint schema.** Each `HintSpec` has a key, label, price, kind (`text`, `list`, `prose`, `image`) and card section. The economy charges the schema's price; the API refuses any hint not offered for that source; the frontend draws the card from the schema it reads at `/api/site`.

**A provider resolves values with giveaways already removed.** The engine asks for `values(entry_id)` and optionally `image(entry_id, kind)`. `TableHints` is the ready-made provider: a value shared by at most one entry, or one family when the corpus has families, names the answer and is never offered. Prose is redacted at ingest (`redact`) and images pass through.

**Pokémonteau's ability ladder stays Pokémon's.** Offering abilities one rung at a time while the rungs together leave more than one family is a corpus-specific rule. A site needing such a rule writes its own provider; the engine's contract doesn't change.

Consequence: hint values are resolved from the corpus at serve time rather than baked into each scheduled day, so improving a hint reaches past puzzles too (Pokémonteau already does this for its derived hints).
