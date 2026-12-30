"""Compare candidate failures with those observed on a baseline."""


def judge(main, got):
    """Return a category and the relevant failure names, preserving input order.

    Lists describe observed failures. None and string errors indicate missing
    evidence. Avoid exposing error text in the comparison result.
    """
    if got is None or isinstance(got, str):
        return "unavailable", []
    if not got:
        return "clean", []
    if not isinstance(main, list):
        return "no_baseline", list(got)
    own = [t for t in got if t not in main]
    return ("new", own) if own else ("baseline", list(got))
