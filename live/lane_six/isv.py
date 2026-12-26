#!/usr/bin/env python3
"""i18n seed validator (#80849) — parity + ICU-subset + HTML safety.

Runnable in CI and by every i18n lane. Given an English reference catalogue and
a target-locale catalogue (JSON maps `{key: ICU-MessageFormat string}`), it
checks the three contract rules (docs/i18n/README.md §3, §8), matching the
backend's `messageformat.rs` ICU subset so a seed that passes here also passes
the backend catalogue tests:

  1. KEY-SET PARITY  — target keys == en keys exactly (no missing, no extra).
  2. PLACEHOLDER PARITY (per key) — the set of ICU argument names in the target
     value == the set in the en value (none dropped, none added).
  3. ICU-VALID + HTML-SAFE — the target value parses under the supported subset
     (named placeholders; plural/select with a required `other`; only the
     `one`/`other` plural categories; apostrophe escaped `''`; NO selectordinal,
     number/date/time skeletons, or offsets) and introduces no raw `<`/`>` beyond what en already has
     (HTML must be entity-encoded — the value renders into email + UI HTML).

Usage:
  i18n-seed-validate.py --en EN.json --target TARGET.json [--lang it]
  i18n-seed-validate.py --self-test     # falsification: each rule fails on purpose

Exit: 0 = valid; 1 = validation failures; 2 = could-not-look (bad args / unreadable / unparseable JSON).
"""
import argparse
import json
import sys

PLURAL_CATEGORIES = {"zero", "one", "two", "few", "many", "other"}
SUPPORTED_PLURAL_CATEGORIES = {"one", "other"}  # en/sv/it/de use only these
UNSUPPORTED_TYPES = {"selectordinal", "number", "date", "time", "duration", "spellout", "ordinal"}


class IcuError(Exception):
    pass


def _parse_args_set(template):
    """Return the set of ICU argument names in `template`, raising IcuError on any
    construct outside the supported subset. Mirrors messageformat.rs: a single `'`
    starts a quoted-literal span to the next `'` or end (`''` = literal `'`), so a
    bare apostrophe must be doubled or it swallows following placeholders."""
    args = set()
    s = template
    n = len(s)

    def parse_message(i, depth):
        # Parse a (sub)message starting at i; stop at an unescaped '}' when depth>0
        # or end of string. Returns the index after the stop.
        while i < n:
            c = s[i]
            if c == "'":
                # apostrophe escaping (simple rule, matching the backend)
                if i + 1 < n and s[i + 1] == "'":
                    i += 2
                    continue
                if i + 1 < n:
                    i += 1
                    while i < n and s[i] != "'":
                        i += 1
                    if i < n:  # consume closing '; absent = quote ran to EOF (valid, matches backend)
                        i += 1
                    continue
                i += 1
                continue
            if c == "{":
                i = parse_arg(i + 1)
                continue
            if c == "}":
                if depth > 0:
                    return i + 1
                raise IcuError("unbalanced '}'")
            i += 1
        if depth > 0:
            raise IcuError("unterminated submessage (missing '}')")
        return i

    def read_ident(i):
        j = i
        while j < n and (s[j].isalnum() or s[j] == "_"):
            j += 1
        return s[i:j], j

    def skip_ws(i):
        while i < n and s[i] in " \t\n\r":
            i += 1
        return i

    def parse_arg(i):
        # i is just after '{'. Forms: {name}  |  {name, type, ...}
        i = skip_ws(i)
        name, i = read_ident(i)
        if not name:
            raise IcuError("empty/invalid argument name")
        args.add(name)
        i = skip_ws(i)
        if i >= n:
            raise IcuError("unterminated argument")
        if s[i] == "}":
            return i + 1
        if s[i] != ",":
            raise IcuError(f"bad argument syntax near {s[i]!r}")
        i = skip_ws(i + 1)
        typ, i = read_ident(i)
        if typ in UNSUPPORTED_TYPES:
            raise IcuError(f"unsupported argument type {typ!r} (subset: plural/select only)")
        if typ not in ("plural", "select"):
            raise IcuError(f"unknown argument type {typ!r}")
        i = skip_ws(i)
        if i >= n or s[i] != ",":
            raise IcuError(f"{typ} needs selectors")
        i = skip_ws(i + 1)
        selectors = set()
        while i < n and s[i] != "}":
            # selector: a plural category / =N / a select keyword
            if s[i] == "=":
                j = i + 1
                while j < n and s[j].isdigit():
                    j += 1
                sel = s[i:j]
                i = j
            else:
                sel, i = read_ident(i)
                if not sel:
                    raise IcuError(f"bad {typ} selector")
            i = skip_ws(i)
            if i >= n or s[i] != "{":
                raise IcuError(f"{typ} selector {sel!r} needs a {{submessage}}")
            if typ == "plural" and not sel.startswith("="):
                if sel not in PLURAL_CATEGORIES:
                    raise IcuError(f"invalid plural category {sel!r}")
                if sel not in SUPPORTED_PLURAL_CATEGORIES:
                    raise IcuError(f"plural category {sel!r} outside the one/other subset")
            selectors.add(sel)
            i = parse_message(i + 1, depth=1)  # recurse into the arm
            i = skip_ws(i)
        if i >= n or s[i] != "}":
            raise IcuError(f"unterminated {typ}")
        if "other" not in selectors:
            raise IcuError(f"{typ} is missing the required 'other' arm")
        return i + 1

    end = parse_message(0, depth=0)
    if end != n:
        raise IcuError("trailing content after message")
    return args


def validate_icu(template):
    """Return (ok, args_or_error)."""
    try:
        return True, _parse_args_set(template)
    except IcuError as e:
        return False, str(e)


def _load(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict) or not all(isinstance(v, str) for v in d.values()):
        raise ValueError(f"{path}: not a flat JSON map of string values")
    return d


def validate(en, target, lang):
    """Return a list of failure strings (empty = valid)."""
    fails = []
    en_keys, t_keys = set(en), set(target)
    for k in sorted(en_keys - t_keys):
        fails.append(f"[{lang}] MISSING key: {k}")
    for k in sorted(t_keys - en_keys):
        fails.append(f"[{lang}] EXTRA key not in en: {k}")
    for k in sorted(en_keys & t_keys):
        en_ok, en_args = validate_icu(en[k])
        if not en_ok:
            # The en reference itself is malformed — report, but still check the target.
            fails.append(f"[{lang}] EN reference {k} is not valid ICU: {en_args}")
            en_args = None
        tv = target[k]
        # en-relative HTML safety: forbid INTRODUCING raw angle brackets where en
        # has none (keeps email HTML-safe), but allow matching en's own literal
        # brackets (e.g. a filename-char list rendered as plain Flutter Text,
        # where an entity would show literally).
        en_has_angle = en.get(k) is not None and ("<" in en[k] or ">" in en[k])
        if ("<" in tv or ">" in tv) and not en_has_angle:
            fails.append(f"[{lang}] introduces raw HTML angle brackets in {k} (en has none; use &lt; / &gt;): {tv!r}")
        # Odd apostrophe count = an unescaped literal apostrophe (ICU needs '').
        # A lone ' silently starts a quote span and corrupts the render (common in
        # Italian elisions l''account / dell''email). en uses '' throughout, so an
        # odd count in a target is a real defect. (Paired escapes '' / '{' stay even.)
        if tv.count("'") % 2 == 1:
            fails.append(f"[{lang}] odd apostrophe count in {k} (unescaped literal? use ''): {tv!r}")
        t_ok, t_args = validate_icu(tv)
        if not t_ok:
            fails.append(f"[{lang}] invalid ICU in {k}: {t_args} — value {tv!r}")
            continue
        if en_args is not None and t_args != en_args:
            fails.append(
                f"[{lang}] placeholder parity {k}: en={sorted(en_args)} "
                f"target={sorted(t_args)} — value {tv!r}"
            )
    return fails


def self_test():
    """Falsification: prove each rule FAILS on a planted bad input and PASSES on good."""
    en = {
        "a.simple": "Save",
        "a.named": "Hi {name}!",
        "a.plural": "{count, plural, one {# day} other {# days}}",
        "a.two": "{actor} shared {file}",
    }
    checks = []

    def expect(label, fails, want_fail):
        bad = (len(fails) > 0) != want_fail
        checks.append((label, not bad, fails))
        return not bad

    # GOOD: a faithful translation passes.
    good = {
        "a.simple": "Spara",
        "a.named": "Hej {name}!",
        "a.plural": "{count, plural, one {# dag} other {# dagar}}",
        "a.two": "{actor} delade {file}",
    }
    expect("good passes", validate(en, good, "t"), want_fail=False)
    # BAD 1: dropped placeholder.
    expect("dropped placeholder fails",
           validate(en, {**good, "a.named": "Hej!"}, "t"), want_fail=True)
    # BAD 2: added placeholder.
    expect("added placeholder fails",
           validate(en, {**good, "a.simple": "Spara {x}"}, "t"), want_fail=True)
    # BAD 3: missing key.
    bad3 = dict(good); del bad3["a.simple"]
    expect("missing key fails", validate(en, bad3, "t"), want_fail=True)
    # BAD 4: extra key.
    expect("extra key fails",
           validate(en, {**good, "a.extra": "x"}, "t"), want_fail=True)
    # BAD 5: raw HTML.
    expect("raw HTML fails",
           validate(en, {**good, "a.simple": "<b>Spara</b>"}, "t"), want_fail=True)
    # BAD 6: unsupported plural category.
    expect("few-category fails",
           validate(en, {**good, "a.plural": "{count, plural, few {x} other {# dagar}}"}, "t"),
           want_fail=True)
    # BAD 7: missing other arm.
    expect("missing-other fails",
           validate(en, {**good, "a.plural": "{count, plural, one {# dag}}"}, "t"),
           want_fail=True)
    # BAD 8: bare apostrophe swallows the placeholder → placeholder parity fails.
    expect("bare-apostrophe-swallow fails",
           validate(en, {**good, "a.named": "det's {name}"}, "t"), want_fail=True)
    # BAD 9: selectordinal rejected.
    expect("selectordinal fails",
           validate({"x": "pos"}, {"x": "{n, selectordinal, other {#:e}}"}, "t"), want_fail=True)

    ok = all(c[1] for c in checks)
    for label, passed, fails in checks:
        print(f"  {'PASS' if passed else 'FAIL'}  {label}" + ("" if passed else f"   (fails={fails})"))
    print(f"self-test: {'ALL PASS' if ok else 'FAILED'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--en")
    ap.add_argument("--target")
    ap.add_argument("--lang", default="target")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    if not a.en or not a.target:
        print("ERROR: --en and --target are required (or --self-test)", file=sys.stderr)
        sys.exit(2)
    try:
        en = _load(a.en)
        target = _load(a.target)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"ERROR: could not read/parse: {e}", file=sys.stderr)
        sys.exit(2)
    fails = validate(en, target, a.lang)
    if fails:
        for f in fails[:200]:
            print(f)
        if len(fails) > 200:
            print(f"... and {len(fails) - 200} more")
        print(f"FAIL [{a.lang}]: {len(fails)} issue(s) across {len(en)} en keys")
        sys.exit(1)
    print(f"OK [{a.lang}]: {len(target)} keys, parity + ICU-subset + HTML-safe vs {len(en)} en keys")
    sys.exit(0)


if __name__ == "__main__":
    main()
