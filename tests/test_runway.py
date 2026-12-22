"""Runway: puzzles and years per depth floor, with the thinnest band binding."""
from dataclasses import dataclass

import pytest

from pymanteau.puzzles.runway import format_runway, runway


@dataclass
class Row:
    seam_depth: int
    band: int = 0
    pool_status: str = "eligible"


def test_counts_servable_rows_at_or_above_each_floor():
    rows = [Row(1)] * 730 + [Row(2)] * 365 + [Row(3)] + [Row(2, pool_status="rejected")] * 99
    depths, floors = runway(rows, floors=(1, 2, 3))
    assert depths == {1: 730, 2: 365, 3: 1}
    assert [(f.floor, f.puzzles) for f in floors] == [(1, 1096), (2, 366), (3, 1)]
    assert floors[1].years == pytest.approx(366 / 365)


def test_allowed_rows_are_servable():
    _, [f] = runway([Row(1, pool_status="allowed")], floors=(1,))
    assert f.puzzles == 1


def test_thinnest_band_binds_at_one_puzzle_a_week():
    rows = [Row(1, band=0)] * 104 + [Row(1, band=1)] * 52
    _, [f] = runway(rows, floors=(1,))
    assert (f.smallest_band, f.band_years) == (52, 1.0)


def test_report_renders_a_table():
    text = format_runway(*runway([Row(1)] * 365))
    assert "| 1 | 365 | ~12 months |" in text
