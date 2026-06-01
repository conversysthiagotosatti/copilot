"""Semantic cleaning before chunking."""

from __future__ import annotations

import re

_HTML_SCRIPT = re.compile(r"<script[^>]*>[\s\S]*?</script>", re.I)
_HTML_STYLE = re.compile(r"<style[^>]*>[\s\S]*?</style>", re.I)
_HTML_TAGS = re.compile(r"<[^>]+>")
_OCR_GARBAGE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_PAGE_NOISE = re.compile(
    r"(?m)^\s*(?:página|page)\s+\d+\s*(?:de|of)\s+\d+\s*$",
    re.I,
)
_MENU_LINE = re.compile(r"(?m)^\s*(?:home|menu|início|login|logout)\s*$", re.I)


def semantic_clean(text: str) -> str:
    t = text or ""
    t = _HTML_SCRIPT.sub("", t)
    t = _HTML_STYLE.sub("", t)
    t = _HTML_TAGS.sub(" ", t)
    t = _OCR_GARBAGE.sub("", t)
    t = _PAGE_NOISE.sub("", t)
    t = _MENU_LINE.sub("", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{4,}", "\n\n\n", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()
