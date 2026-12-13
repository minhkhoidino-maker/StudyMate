"""Formulas hidden behind private characters come back safely (A07, B05 from the 2026-12-13 run:
POST /quiz crashed with IndexError on a Book whose text already held private characters)."""

from src.exams.generator import _Hidden


def test_private_characters_in_the_text_do_not_crash_the_restore():
    hidden = _Hidden("Icon  then $x^2$ and  more")
    assert hidden.back(hidden.text) == "Icon  then $x^2$ and  more"


def test_an_unknown_private_character_is_dropped():
    hidden = _Hidden("plain text")
    assert hidden.back(" word") == " word"
