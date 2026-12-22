"""A tiny site for command-line and API tests: a few Pokémon with real phonemes."""
from datetime import date

from pymanteau.corpus import Entry
from pymanteau.site import Branding, Site

PHONEMES = {
    "eevee": ("IY1", "V", "IY0"),
    "vaporeon": ("V", "EY1", "P", "ER0", "IY0", "N"),
    "charmander": ("CH", "AA1", "R", "M", "AE0", "N", "D", "ER0"),
    "armarouge": ("AA1", "R", "M", "ER0", "JH", "OW2"),
    "voltorb": ("V", "AO1", "L", "T", "AO2", "R", "T"),
    "torterra": ("T", "AO0", "R", "T", "EH1", "R", "AH0"),
    "bulbasaur": ("B", "AH0", "L", "B", "AE1", "S", "UW0", "ER0"),
    "squirtle": ("S", "K", "W", "ER1", "T", "AH0", "L"),
}


def entries():
    return {
        key: Entry(id=key, name=key.title(), phonemes=ph, order=i + 1)
        for i, (key, ph) in enumerate(PHONEMES.items())
    }


def site(db_path=None, **kw):
    return Site(
        slug="fixture",
        branding=Branding(title="Fixturemanteau", word_label="Fixturemanteau", source_label="Pokémon", source_plural="Pokémon"),
        load_entries=entries,
        epoch=date(2026, 12, 1),
        db_path=db_path,
        **kw,
    )


SITE = site()


def hints():
    """Fixture hints: colour is shared by eevee and charmander but unique to
    vaporeon (a giveaway there); every entry has a prose entry."""
    from pymanteau.hints import HintSpec, TableHints, redact

    schema = [
        HintSpec("color", "Color", 5, "text", "Looks"),
        HintSpec("entry", "Pokédex entry", 15, "prose"),
    ]
    colors = {"eevee": "brown", "charmander": "brown", "vaporeon": "blue"}
    table = {
        key: {"color": colors.get(key), "entry": redact(f"{key.title()} is a fixture.", [key])}
        for key in PHONEMES
    }
    return TableHints(schema, table)
