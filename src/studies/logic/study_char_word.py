"""Generate character study rows with example words and pinyin."""

import random
from collections import defaultdict

from pypinyin import Style, lazy_pinyin

from studies.models import WordEntry

from . import words_gen


def generate_content(characters: list[str]) -> list[dict[str, str]]:
    if not characters:
        return []

    words_by_char = defaultdict(list)
    for word in words_gen.generate_words_max_score(characters):
        for char in characters:
            if char in word:
                words_by_char[char].append(word)

    rows = []
    for char in characters:
        preferred_words = words_by_char[char]
        if preferred_words:
            word = random.choice(preferred_words)
        else:
            # Relax the review and frequency filters before using the character alone.
            word = (
                WordEntry.objects.filter(word__contains=char)
                .exclude(word=char)
                .values_list('word', flat=True)
                .first()
            ) or char

        syllables = lazy_pinyin(word, style=Style.TONE, errors='ignore')
        pinyin = ' '.join(syllables) if len(syllables) == len(word) else ''
        rows.append({'char': char, 'word': word, 'pinyin': pinyin})

    return rows
