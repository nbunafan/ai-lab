"""Policy-only operations over already ranked candidates. No model or DB dependencies."""
from collections import Counter

# The upper bound of the fusion score is 2.3 / 9 + 0.027 on this retriever.
SCORES = (0., .16, .18, .20, .22, .23, .24, .25, .26, .27, .28)
GAPS = (0., .002, .005, .01, .015, .02, .025, .03, .04)
METHODS = ("original", "no_gap", "single", "dual")
GROUPS = ("routine", "confusable", "outside")


def decide(row, minimum, gap):
    """A policy returns every applicable review reason. An empty list allows a quote."""
    reasons = list(row["guards"])
    if row["top"][0]["fusion"] < minimum:
        reasons.append("首条融合分低于阈值")
    if row["gap"] < gap:
        reasons.append("候选分差低于阈值")
    return reasons


def outcome(row, reasons):
    if reasons:
        return "held"
    if not row["manual"] and row["top"][0]["id"] == row["expected"]:
        return "correct"
    return "wrong"


def summarize(rows, decisions):
    if len(rows) != len(decisions):
        raise ValueError("Each row must have exactly one decision")
    counts = Counter(outcome(row, reasons) for row, reasons in zip(rows, decisions))
    good, wrong, held = counts["correct"], counts["wrong"], counts["held"]
    unknown = sum(r["expected"] == "OUT" for r in rows)
    unknown_held = sum(r["expected"] == "OUT" and bool(reasons)
                       for r, reasons in zip(rows, decisions))
    protected = sum(r["manual"] and r["expected"] != "OUT" for r in rows)
    protected_held = sum(r["manual"] and r["expected"] != "OUT" and bool(reasons)
                         for r, reasons in zip(rows, decisions))
    accepted = good + wrong
    return dict(n=len(rows), correct=good, wrong=wrong, held=held, accepted=accepted,
                precision=round(good / accepted, 6) if accepted else None,
                coverage=round(accepted / len(rows), 6) if rows else None,
                unknown=unknown, unknown_held=unknown_held,
                specialist=protected, specialist_held=protected_held, utility=good-5*wrong)


def validate_settings(rows, minimum, gap):
    if len(rows) != 27 or any(row["kind"] != "validation" for row in rows):
        raise ValueError("Threshold changes are limited to the 27 validation questions.")
    if minimum not in SCORES or gap not in GAPS:
        raise ValueError("Use an entry from the declared grid.")
    decisions = [decide(row, minimum, gap) for row in rows]
    return dict(minimum=minimum, gap=gap, **summarize(rows, decisions))


def choose(rows, with_gap):
    choices = (validate_settings(rows, s, g) for s in SCORES for g in (GAPS if with_gap else (0.,)))
    return max(choices, key=lambda x: (x["utility"], -x["wrong"], x["minimum"], x["gap"]))


def acceptance(stats, original):
    return {
        "outside": stats["unknown_held"] == stats["unknown"] == 20,
        "precision": stats["accepted"] > 0 and 100*stats["correct"] >= 95*stats["accepted"],
        "quantity": stats["correct"] >= original["correct"],
    }
