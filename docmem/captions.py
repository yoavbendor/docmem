"""Which lines of a document are the caption of a picture, for the readers that report pictures (Word and PDF)."""

from __future__ import annotations

import re

_WORDS = r"figure|fig|abbildung|abb|bild|image|photo|picture|illustration|diagram|plate|איור|תרשים|תמונה"
_NUMBER = r"\s*(?:[A-Z][.\-–]?)?\d+(?:[.\-–]\d+)*[a-z]?"
CAPTION_WORD = re.compile(rf"(?:{_WORDS})\b", re.I)
# what follows the number tells "Figure 3. Valves" and "Figure 3 Valves" from "Figure 3 shows the valves"
_CAPTION = re.compile(rf"(?:{_WORDS})\.?{_NUMBER}\s*(?:[:)|]|\.(?!\d)|[–—-](?=\s|$)|$|(?-i:(?=[^\W\d_a-z])))", re.I)
_TABLE = re.compile(rf"(?:table|tabelle|tab|טבלה)\.?{_NUMBER}\b", re.I)


def is_caption(text: str) -> bool:
    """"Figure 3. Valves", and not a sentence about a figure or a label such as "image 4-bit"."""
    return bool(_CAPTION.match(text)) and (not text[0].islower() or text.startswith("fig"))


def is_table_caption(text: str) -> bool:
    return bool(_TABLE.match(text))


def words(text: str, most: int = 60) -> str:
    return " ".join(text.split()[:most])
