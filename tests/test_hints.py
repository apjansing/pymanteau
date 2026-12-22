"""Hint providers: the generic giveaway screen, images, and prose redaction."""
import pytest

from pymanteau.hints import HintSpec, TableHints, image_files, redact

SCHEMA = [
    HintSpec("element", "Element", 5, "text"),
    HintSpec("work", "Work", 5, "list"),
    HintSpec("entry", "Paldeck entry", 15, "prose"),
    HintSpec("silhouette", "Silhouette", 20, "image"),
]
TABLE = {
    "foxparks": {"element": "fire", "work": ["kindling"], "entry": "A fox."},
    "sparkit": {"element": "electric", "work": ["generating", "handiwork"], "entry": "A cat."},
    "jolthog": {"element": "electric", "work": ["generating"], "entry": "A hog."},
    "flambelle": {"element": "fire", "work": ["kindling"], "entry": ""},
}


def test_a_value_only_one_entry_has_is_withheld():
    hints = TableHints(SCHEMA, TABLE)
    assert hints.values("foxparks") == {"element": "fire", "work": ["kindling"], "entry": "A fox."}
    # Sparkit's work list is unique (a giveaway); its element is shared.
    assert hints.values("sparkit") == {"element": "electric", "entry": "A cat."}


def test_list_values_compare_as_sets():
    table = {"a": {"work": ["x", "y"]}, "b": {"work": ["y", "x"]}}
    assert TableHints(SCHEMA, table).values("a") == {"work": ["x", "y"]}


def test_families_count_once():
    # Two members of one family sharing a value is still a giveaway.
    hints = TableHints(SCHEMA, TABLE, family={"foxparks": "fox", "flambelle": "fox"})
    assert "element" not in hints.values("foxparks")


def test_empty_values_are_not_offered():
    assert "entry" not in TableHints(SCHEMA, TABLE).values("flambelle")


def test_answer_space_limits_who_counts():
    # With jolthog out of the answer space, "electric" names sparkit.
    hints = TableHints(SCHEMA, TABLE, answer_space=["foxparks", "sparkit", "flambelle"])
    assert "element" not in hints.values("sparkit")


def test_images(tmp_path):
    (tmp_path / "silhouette").mkdir()
    (tmp_path / "silhouette" / "foxparks.png").write_bytes(b"png")
    hints = TableHints(SCHEMA, TABLE, images=image_files(tmp_path))
    assert hints.values("foxparks")["silhouette"] is True
    assert "silhouette" not in hints.values("sparkit")
    assert hints.image("../etc", "silhouette") is None
    assert hints.image("foxparks", "nope") is None


def test_redact_masks_the_entrys_names():
    text = "Foxparks lights fires. A FOXPARKS's tail is hot; foxparksian is fine."
    assert redact(text, ["Foxparks"]) == "___ lights fires. A ___'s tail is hot; foxparksian is fine."


def test_kind_is_validated():
    with pytest.raises(ValueError):
        HintSpec("x", "X", 1, "video")
