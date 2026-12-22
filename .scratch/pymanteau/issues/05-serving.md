# Serving: economy, grading, hints, API

Type: task

Port the point-bank economy, word grading with letter feedback, order-insensitive source grading (alternatives for ambiguous legacy rows), and the API from Pokémonteau's `app.py` as a Flask app factory: `create_app(site)`.

**Hint schema.** The corpus declares its hints (key, label, price, kind: text / list / prose / image) and resolves a source's hint values; a corpus-supplied giveaway check filters them. The economy validates purchases against the schema instead of a hard-coded tuple.

`GET /api/site` returns branding and the hint schema for the frontend.

## Done when

The API plays a full day over a fixture corpus in tests: session, reveal, wrong guess, lock-in, answer reveal.
