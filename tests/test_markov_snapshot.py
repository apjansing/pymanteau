"""Tests for the phoneme-chain snapshot (committed artifact <-> in-memory counts).

The snapshot *is* the chain: the corpus it was trained on isn't in the repo, and
seam scoring reads its weights straight from the file (Pokémonteau ADR-0020).
"""
import json
import os

from pymanteau.linguistics.markov_chain import (
    DEFAULT_SNAPSHOT_PATH,
    MarkovChain,
)


def _chain():
    return MarkovChain()


class TestSnapshotRoundTrip:
    def test_export_then_load_preserves_counts(self, tmp_path):
        chain = _chain()
        chain._counts = {("AA0", "B"): 3, ("V", "EY1"): 10, ("S", "T"): 1}
        path = str(tmp_path / "chain.json")

        written = chain.export_snapshot(path)
        assert written == 3

        restored = _chain()
        loaded = restored.load_from_snapshot(path)
        assert loaded == 3
        assert dict(restored._counts) == {
            ("AA0", "B"): 3,
            ("V", "EY1"): 10,
            ("S", "T"): 1,
        }

    def test_export_drops_zero_counts_and_sorts(self, tmp_path):
        chain = _chain()
        chain._counts = {("Z", "A"): 5, ("AA0", "B"): 2, ("V", "EY1"): 0}
        path = str(tmp_path / "chain.json")
        chain.export_snapshot(path)

        payload = json.loads(open(path, encoding="utf-8").read())
        pairs = [(t["from"], t["to"]) for t in payload["transitions"]]
        assert pairs == [("AA0", "B"), ("Z", "A")]  # zero dropped, sorted
        assert payload["total_observations"] == 7


class TestWeights:
    def test_weights_normalize_per_source_phoneme(self):
        chain = _chain()
        chain._counts = {("AA0", "B"): 3, ("AA0", "D"): 1, ("V", "EY1"): 10, ("S", "T"): 0}
        assert chain.weights() == {("AA0", "B"): 0.75, ("AA0", "D"): 0.25, ("V", "EY1"): 1.0}

    def test_seam_scorer_reads_the_committed_chain(self):
        from pymanteau.linguistics.seam import SeamScorer

        weights = MarkovChain.from_snapshot().weights()
        scorer = SeamScorer.from_snapshot()
        assert scorer.transition_weight("AH0", "N") == weights[("AH0", "N")] > 0.3
        assert scorer.transition_weight("NG", "NG") == 0.0  # never observed


class TestCommittedSnapshot:
    def test_committed_snapshot_is_valid(self):
        assert os.path.exists(DEFAULT_SNAPSHOT_PATH)
        payload = json.loads(open(DEFAULT_SNAPSHOT_PATH, encoding="utf-8").read())
        transitions = payload["transitions"]
        assert transitions, "committed chain snapshot is empty"
        assert all(t["count"] > 0 for t in transitions)
        assert payload["total_observations"] == sum(t["count"] for t in transitions)
