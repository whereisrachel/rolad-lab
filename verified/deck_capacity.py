"""CPU allocation only. No training decisions or evidence are produced here."""

def choose_limit(report):
    base = report["one_worker_gpu"]
    tests = report["tests"]
    if base <= 0 or not tests:
        raise ValueError("missing baseline")
    limit = 1
    peak = 0
    for n, row in enumerate(tests[:2], 2):
        if (row["workers"] != n or not row["trace"] or not row["weight"]
                or any(row[k] != tests[0][k] for k in ("trace", "weight"))):
            raise ValueError("inconsistent benchmark")
        if row["updates"] < 4 or row["gpu"] < .90 * base or row["estimated_per_hour"] <= peak:
            break
        limit, peak = n, row["estimated_per_hour"]
    return limit


def adjust(cap, width, base, rate, streak):
    """Back off on sustained contention. Require two healthy windows to expand."""
    if not (1 <= width <= cap <= 3 and base > 0 and rate >= 0):
        raise ValueError("invalid worker budget")
    ratio = rate / base
    if ratio < .80:
        return 1, 0
    if ratio < .90:
        streak = min(streak, 0) - 1
        if streak <= -2:
            return max(1, width - 1), 0
    elif ratio >= (.93 if width == 1 else .94):
        streak = max(streak, 0) + 1
        if streak >= 2:
            return min(cap, width + 1), 0
    else:
        streak = 0
    return width, streak
