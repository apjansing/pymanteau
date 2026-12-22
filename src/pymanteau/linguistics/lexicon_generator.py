"""
Generates an ARPAbet pronunciation lexicon for a corpus's names, using g2p_en's
neural predictor as the source.

The result can be:
  - Injected into g2p.cmu so subsequent g2p_en calls use the fast
    dictionary path instead of the slower neural fallback
    (see ``pymanteau.linguistics.pronunciation.pronounce``).
  - Rendered as a reviewable Python file for manual correction
    (``generate_as_python``).
"""
import logging
from typing import Iterable

from g2p_en import G2p


class LexiconGenerator:
    def __init__(self, g2p: G2p):
        self.g2p = g2p

    def generate(self, names: Iterable[str]) -> dict[str, list[list[str]]]:
        """
        Predict each name's ARPAbet pronunciation via the neural path
        (bypassing cmudict lookups).

        Returns a dict in cmudict format:
            { "charizard": [["CH", "EH1", "R", "IH0", "Z", "AA2", "R", "D"]], ... }
        """
        lexicon: dict[str, list[list[str]]] = {}
        for name in sorted(set(names)):
            lookup_key = (name or "").strip()
            if not lookup_key:
                continue
            prediction = self.g2p.predict(lookup_key)
            lexicon[lookup_key] = [prediction]
            logging.debug(f"  {lookup_key!r:30s}  ->  {prediction}")

        logging.info(f"Generated pronunciation lexicon for {len(lexicon)} names.")
        return lexicon

    def generate_as_python(
        self, entries: dict[str, list[list[str]]], *, variable: str = "LEXICON"
    ) -> str:
        """
        Render a generated lexicon as a reviewable Python source string: a draft
        to copy corrections from into a corpus's curated lexicon.
        """
        lines = [
            '"""',
            "Generated ARPAbet pronunciations (g2p_en neural predictions).",
            "",
            "REVIEW before copying corrections into the curated lexicon.",
            "Invented names often mispredict: CH- read as K-, silent letters voiced,",
            "and multi-word names may need each word as its own entry.",
            '"""',
            "",
            f"{variable}: dict[str, list[list[str]]] = {{",
        ]
        for key in sorted(entries):
            lines.append(f"    {key!r}: {entries[key]!r},")
        lines += ["}", ""]
        return "\n".join(lines)
