from __future__ import annotations

import math
from .common import CpxError


def compare(expected: bytes, actual: bytes, policy: str = "tokens", *, abs_tol: float = 1e-6,
            rel_tol: float = 1e-6) -> tuple[bool, str]:
    if policy not in {"tokens", "exact", "float"}:
        raise CpxError(f"Unsupported checker: {policy}")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in (abs_tol, rel_tol)):
        raise CpxError("Floating point tolerances must be finite and nonnegative")
    if policy == "exact":
        if expected == actual:
            return True, ""
        index = next((i for i, (a, b) in enumerate(zip(expected, actual)) if a != b), min(len(expected), len(actual)))
        return False, f"Byte {index + 1}: expected {expected[index:index+30]!r}, received {actual[index:index+30]!r}"
    # Decode to support Unicode whitespace; invalid UTF-8 remains byte-distinguishable.
    want = expected.decode("utf-8", "surrogateescape").split()
    got = actual.decode("utf-8", "surrogateescape").split()
    for i in range(max(len(want), len(got))):
        a = want[i] if i < len(want) else None
        b = got[i] if i < len(got) else None
        equal = a == b
        if policy == "float" and a is not None and b is not None:
            try:
                x, y = float(a), float(b)
                equal = math.isfinite(x) and math.isfinite(y) and math.isclose(x, y, rel_tol=rel_tol, abs_tol=abs_tol)
            except ValueError:
                pass  # Nonnumeric labels still require exact token equality.
        if not equal:
            return False, f"Token {i + 1}: expected {a!r}, received {b!r}"
    return True, ""
