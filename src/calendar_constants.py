"""Calendar facts shared by the data generator and the forecast features.

Kept in one place on purpose: the generator makes holidays sell less, and the forecast learns that effect
from the same list. If the two lists drift apart the model silently loses a signal.
"""

# Fixed-date holidays (month, day) when stores trade less
HOLIDAYS = frozenset({(1, 1), (3, 24), (4, 2), (5, 1), (5, 25), (6, 20), (7, 9), (12, 8), (12, 25)})
