"""Random play order (``DoRandom`` in ``Random.cpp``)."""

import random
from typing import TypeVar

T = TypeVar("T")


def do_random(items: list[T], last_not_first: bool = False) -> list[T]:
    """A shuffled copy of ``items``.

    With ``last_not_first`` the item that was last cannot come first, so
    when a list is reshuffled after playing through, nothing repeats.
    """
    if not items:
        return []

    last = items[-1]
    result = list(items)
    random.shuffle(result)

    if last_not_first and len(result) > 1 and result[0] == last:
        middle = len(result) // 2
        result[0], result[middle] = result[middle], result[0]
    return result
