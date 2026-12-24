"""Literal, token-aware matching shared by CV analysis and ranking."""
import re
from functools import lru_cache


@lru_cache(maxsize=8192)
def pattern(skill):
    return re.compile(r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#]|\.\w)")


def extract(text, vocabulary):
    normal = text.casefold()
    return {skill for skill in vocabulary if skill and pattern(skill.casefold()).search(normal)}
