"""Seeded typos for the B3 robustness test: the same seed always gives the same noisy query."""

from __future__ import annotations

import random

# QWERTY neighbours, for substitutions a person could actually make.
_NEAR = {c: n for c, n in zip("qwertyuiopasdfghjklzxcvbnm",
                              ["wa", "qes", "wrd", "etf", "ryg", "tuh", "yij", "uok", "ipl", "ol",
                               "qsz", "awdx", "sefc", "drgv", "fthb", "gyjn", "hukm", "jil", "ko",
                               "asx", "zsdc", "xdfv", "cfgb", "vghn", "bhjm", "njk"])}


def typo(word: str, rng: random.Random) -> str:
    """One edit: swap two neighbouring letters, drop one, double one, or hit a neighbour key."""
    i = rng.randrange(1, len(word) - 1)          # keep the first and last letter
    op = rng.choice(("swap", "drop", "double", "near"))
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if op == "drop":
        return word[:i] + word[i + 1:]
    if op == "double":
        return word[:i] + word[i] + word[i:]
    near = _NEAR.get(word[i].lower(), word[i])
    return word[:i] + rng.choice(near) + word[i + 1:]


def perturb(query: str, rate: float, seed: int, key: str = "") -> str:
    """Typos in about `rate` of the words longer than three letters (at least one). The
    random stream depends on the seed and on `key` (the question id), so changing one
    question never changes another's noise."""
    rng = random.Random(f"{seed}:{key}:{query}")
    words = query.split(" ")
    eligible = [i for i, w in enumerate(words) if len(w.strip("?,.;:")) > 3 and w.strip("?,.;:").isalpha()]
    if not eligible:
        return query
    count = max(1, round(rate * len(eligible)))
    for i in sorted(rng.sample(eligible, min(count, len(eligible)))):
        core = words[i].strip("?,.;:")
        words[i] = words[i].replace(core, typo(core, rng), 1)
    return " ".join(words)
