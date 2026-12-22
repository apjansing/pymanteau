# pymanteau is a library, and each site is its own repo and stack

Pokémonteau's engine is wanted for other corpora (Palworld first, movies later). Two shapes were on the table: a template repo each site copies, or a library each site depends on.

**A library.** Sites depend on `pymanteau` (a git dependency, pinned to a tag) and supply a corpus, branding and settings. A fix to splicing, grading or selection lands once and reaches every site on its next bump. A template would fork the engine per site, and Pokémonteau's history shows the engine is where most changes happen.

**One stack per site.** Each site is its own repo with its own compose stack and database. One deployment serving several sites (host or path routing, a database each) would save a few hundred MB of RAM per extra site, but couples their deploys and outages. A cheap path-routed launch (`pokemonteau.com/palmanteau`) can still put two stacks behind one Caddy.

**The frontend is one app themed at runtime.** The React app reads the site's branding and hint schema from the API, so every site ships the same build. Corpus-specific UI is limited to what the hint schema can describe.

Pokémonteau moves onto the library in steps: generation first (to prove the extraction reproduces its live pool), serving last.
