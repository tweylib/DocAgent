"""Locate quotations while tolerating typography, never paraphrasing.

The stored quote is always an exact slice of the original source. This handles
French curly apostrophes and non-breaking spaces without approximate matching.
"""
import re


def canonical(text):
    characters, offsets = [], []
    for index, char in enumerate(text):
        if char.isspace():
            if characters and characters[-1] == ' ':
                continue
            char = ' '
        elif char in ('’', '‘', 'ʼ'):
            char = "'"
        elif char in ('‐', '‑'):
            char = '-'
        characters.append(char)
        offsets.append(index)
    return ''.join(characters), offsets


def locate_quote(source, quote, unique=True):
    if not quote.strip():
        return None
    count = source.count(quote)
    if count and (not unique or count == 1):
        start = source.index(quote)
        return start, start + len(quote)
    if count > 1 and unique:
        return None
    normalized, offsets = canonical(source)
    target, _ = canonical(quote)
    matches = list(re.finditer(re.escape(target), normalized))
    if not matches or (unique and len(matches) != 1):
        return None
    match = matches[0]
    return offsets[match.start()], offsets[match.end() - 1] + 1
