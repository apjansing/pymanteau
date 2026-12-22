"""
Bigram phoneme Markov chain over ARPAbet phoneme symbols.

The chain is trained on plain-text English and lives as a committed snapshot of
bigram counts (``phoneme_chain.json``); seam scoring reads its weights from there
(``weights()``), so nothing at generation time needs the corpus or a database.

Workflow
--------
1. ``train_from_files(file_names, phonetic_parser)`` accumulates bigram counts in
   memory from one or more plain-text corpora (``load_from_snapshot()`` first to
   add on top of the committed chain instead of replacing it).
2. ``export_snapshot()`` writes the counts back to the committed artifact.
3. ``weights()`` normalizes them: ``weight(A→B) = count(A→B) / Σ count(A→*)``.
"""
import json
import logging
import os
from collections import defaultdict

# Committed snapshot of the trained chain's bigram counts. The chain is trained
# on a plain-text English corpus that does not live in the repo, so this artifact
# is the chain.
DEFAULT_SNAPSHOT_PATH = os.path.join(os.path.dirname(__file__), "phoneme_chain.json")


class MarkovChain:
    def __init__(self):
        # (from_phoneme, to_phoneme) -> observed count
        self._counts: dict[tuple[str, str], int] = defaultdict(int)

    @classmethod
    def from_snapshot(cls, path: str = DEFAULT_SNAPSHOT_PATH) -> "MarkovChain":
        chain = cls()
        chain.load_from_snapshot(path)
        return chain

    # ------------------------------------------------------------------
    # Training (in-memory accumulation)
    # ------------------------------------------------------------------

    def train_from_phoneme_sequence(self, sequence: list[str]) -> None:
        """Accumulate bigram counts from a single phoneme sequence."""
        # Filter to real phoneme tokens (skip spaces / punctuation emitted by g2p)
        tokens = [t for t in sequence if t and not t.isspace() and t != " "]
        for i in range(len(tokens) - 1):
            self._counts[(tokens[i], tokens[i + 1])] += 1

    def train_from_text_file(self, path: str, phonetic_parser) -> None:
        """Parse every line of a plain-text file and accumulate bigram counts."""
        logging.info(f"Training from {path!r}...")
        lines_processed = 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                phonemes = phonetic_parser.parse(line)
                self.train_from_phoneme_sequence(phonemes)
                lines_processed += 1
        logging.info(f"  {lines_processed} lines processed from {path!r}.")

    def train_from_files(self, file_names: list[str], phonetic_parser) -> None:
        """Public entry point: train from one or more plain-text file paths."""
        for path in file_names:
            self.train_from_text_file(path, phonetic_parser)
        total_bigrams = sum(self._counts.values())
        logging.info(
            f"Training complete: {len(self._counts)} unique bigrams, "
            f"{total_bigrams} total observations."
        )

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def counts(self) -> dict[tuple[str, str], int]:
        """Observed ``(from, to) -> count`` (zero counts dropped)."""
        return {pair: count for pair, count in self._counts.items() if count}

    def weights(self) -> dict[tuple[str, str], float]:
        """Normalized transition weights for every observed bigram:
        ``count(A→B) / Σ count(A→*)``. Unobserved bigrams are absent (weight 0)."""
        totals: dict[str, int] = defaultdict(int)
        for (a, _), count in self._counts.items():
            totals[a] += count
        return {
            (a, b): count / totals[a]
            for (a, b), count in self._counts.items()
            if count and totals[a]
        }

    # ------------------------------------------------------------------
    # Snapshot (committed artifact <-> in-memory counts)
    # ------------------------------------------------------------------

    def export_snapshot(self, path: str = DEFAULT_SNAPSHOT_PATH) -> int:
        """Write the in-memory bigram counts to a JSON snapshot file.

        Counts are the chain's source of truth — weights are recomputed from them
        — so the snapshot stores ``(from, to, count)`` triples only, sorted for
        stable diffs. Returns the number of transitions written.
        """
        transitions = [
            {"from": a, "to": b, "count": count}
            for (a, b), count in sorted(self._counts.items())
            if count
        ]
        payload = {
            "description": "Trained phoneme bigram chain (counts; weights are count/Σcount).",
            "total_observations": sum(t["count"] for t in transitions),
            "transitions": transitions,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent="\t")
            handle.write("\n")
        logging.info(f"Wrote {len(transitions)} transitions to snapshot {path!r}.")
        return len(transitions)

    def load_from_snapshot(self, path: str = DEFAULT_SNAPSHOT_PATH) -> int:
        """Load bigram counts from a JSON snapshot into ``self._counts`` (additive,
        so training can continue on top of it). Returns the number loaded."""
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        transitions = payload.get("transitions", [])
        for entry in transitions:
            a = (entry.get("from") or "").strip()
            b = (entry.get("to") or "").strip()
            count = entry.get("count") or 0
            if a and b and count:
                self._counts[(a, b)] += count
        logging.info(f"Loaded {len(transitions)} transitions from snapshot {path!r}.")
        return len(transitions)
