#!/usr/bin/env python3
"""optional_looks.py tick [--dry]: two looks at the newest commit of each open change, which NO landing waits for and nothing but this log reads.

The operator, 26 Dec 2026 (q93 and q94): "only if it doesn't slow down the build train. Use optional runs as availability dictates." The observer, 28 Dec 2026.
  LIST   a change that adds a file under deploy/sampleci: quick_manifest.py (git only, under a second, no slot): is the new file in the package list?
  WORDS  a change of chat/assets/i18n/en.json: the nine word tests of the chat, about 20 s. One row for up to MAX changes, placed at MAIN's tip and never at
         the change's own commit (the signer refuses a commit while a row runs there). It runs the nine at main first, then at each change: a test that
         main fails too is main's own. The row starts only in places nobody needs (optional_run.places) and with the processors under 90 % (host_busy.FULL; not read =
         no start), and gives way as optional_run.py does: its changes go into the next row.
The row ends 0 when it looked, reds or not, and each line it prints begins with "opt-words": the signer takes failing tests of a row at main's tip for main's own
(INHERITED), and must never read a change's red there. The result stands in results.log:
  WORDS #<pr> <commit> CLEAN | OWN-RED: <tests> | MAIN-TOO: <tests> | NOT-LOOKED: <why>      LIST #<pr> <commit> MISSING: <file>
On: the file ~/train-v3/OPTIONAL-LOOKS-ON; without it nothing is read and nothing starts. State: ~/train-v3/optional-looks/. No GitHub API call."""
import os, re, subprocess, sys, time
HOME = os.path.expanduser("~"); HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["OPTRUN_STATE"] = os.environ["PAIRWATCH_STATE"] = os.environ.get("OPTLOOK_STATE", HOME + "/train-v3/optional-looks")      # before the imports
sys.path[:0] = [HERE, os.path.join(HERE, "measure")]
import optional_run as O, pairwatch as P, quick_manifest as Q
ON = os.environ.get("OPTLOOK_ON", HOME + "/train-v3/OPTIONAL-LOOKS-ON")
EN, SHIPS = "chat/assets/i18n/en.json", "deploy/sampleci/"
EVERY, MAX, KEEP = 10 * 60, 12, 600
NINE = ["i18n_de_addresses_sie", "i18n_de_level_is_stufe", "i18n_de_sensitivity_label_word", "i18n_icu_apostrophe_catalogue", "i18n_no_capitals", "i18n_no_key_twice",
        "i18n_one_word_for_one_thing", "i18n_server_copy_says_the_same", "s28_6a_sign_in_code_words"]


def step(heads):
    """The row's one step. Every line of its own starts with "opt-words" and holds "passed" or "failed": the row's log keeps only such lines.
    Never write a name in braces here: systemd-run takes it out before the shell sees it (28 Dec 2026: no file names arrived, and each look ran the whole chat suite until its 240 s were over).
    A look ended by a signal ends the row: the stop script reaches only the inner timeout (the same day: a row "stopped" at 06:12 went on until 06:41)."""
    return ("T:opt-words|( export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; V=$(flutter --version 2>/dev/null); case $V in *3.44.2*) ;; *) echo \"opt-words look failed: no flutter 3.44.2\"; exit 7;; esac; cd ../chat || exit 9; M=$(git rev-parse HEAD); L=$(mktemp); "
            f"for h in $M {' '.join(heads)}; do k=${{h:0:10}}; git checkout -q -f --detach $h 2>/dev/null || {{ echo \"opt-words $k look failed: no commit\"; continue; }}; "
            f"T=; for f in {' '.join(n + '_test.dart' for n in NINE)}; do [ -f test/$f ] && T=\"$T test/$f\"; done; "
            "[ -n \"$T\" ] || { echo \"opt-words $k look failed: no test file\"; continue; }; "
            "flutter pub get --enforce-lockfile > $L 2>&1 || { echo \"opt-words $k look failed: pub get\"; continue; }; "
            "timeout 240 flutter test --no-pub --concurrency=4 --reporter expanded $T > $L 2>&1; r=$?; "
            "case $r in 0) echo \"opt-words $k all passed\";; 1) echo \"opt-words $k tests failed\"; sed -n \"s/^.*_test[.]dart: \\(.*\\) [[]E[]]$/opt-words $k failed test: \\1/p\" $L > $L.r; sort -u $L.r; rm -f $L.r;; "
            "*) echo \"opt-words $k look failed: rc $r\"; [ $r -gt 128 ] && break;; esac; done; git checkout -q -f --detach $M; rm -f $L; exit 0 )")


def read_row(tag):
    """{first ten of a commit: [] all passed, [names] failed, or a text: why it was not looked at} from the row's log."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", tag): return {}
    try:
        r = subprocess.run(["bash", P.RCMD, tag], capture_output=True, text=True, timeout=90, env={**os.environ, "L6CMD": f"grep -ahoE '^opt-words [0-9a-f]{{10}} .*' ~/review_lane/detached/{tag}.log"})
    except (OSError, subprocess.SubprocessError): return {}
    out = {}
    for l in r.stdout.splitlines():
        m = re.fullmatch(r"opt-words ([0-9a-f]{10}) (.*)", l.strip())
        if not m: continue
        k, t = m.groups()
        if t == "all passed": out[k] = []
        elif t.startswith("look failed: "): out[k] = t[13:]
        elif t == "tests failed": out.setdefault(k, [])
        elif t.startswith("failed test: ") and isinstance(out.get(k), list): out[k].append(t[13:])
        if t == "tests failed": out[k] = out[k] or ["(name not read)"]
        elif isinstance(out.get(k), list) and len(out[k]) > 1 and out[k][0] == "(name not read)": out[k] = out[k][1:]
    return out


def judge(main, got):
    if got is None or isinstance(got, str): return "NOT-LOOKED: " + (got or "no line in the row's log")
    if not got: return "CLEAN"
    if not isinstance(main, list): return "NOT-LOOKED: main itself was not looked at; failed here: " + P.short(got, 9)
    own = [t for t in got if t not in main]
    return ("OWN-RED: " + P.short(own, 9)) if own else ("MAIN-TOO: " + P.short(got, 9))


def heads():
    """[(pr, commit)] of the open changes, as lane 6's loop wrote them."""
    try: L = [l.rstrip("\n").split("\t") for l in open(O.RR + "/pr-heads.tsv")]
    except OSError: return []
    return [(x[0], x[1]) for x in L if len(x) >= 2 and x[0].isdigit() and re.fullmatch(r"[0-9a-f]{40}", x[1])]


def have(h):
    if subprocess.run(["git", "-C", P.REPO, "cat-file", "-e", h + "^{commit}"], capture_output=True).returncode == 0: return True
    return False       # lane 6's loops fetch each open change; one that is not here yet is looked at in a later pass


def tick(dry):
    if not os.path.exists(ON): print("OPTIONAL-LOOKS off"); return 0
    os.makedirs(P.STATE, exist_ok=True); st = P.load("state.json", {}); now = int(time.time())
    seen, todo = st.setdefault("seen", []), st.setdefault("todo", [])
    def say(name, line):
        print(line)
        if not dry: P.log(name, line)
    P.git("fetch", "-q", "origin", "main"); tip = P.git("rev-parse", "origin/main").strip()
    now_open = heads()
    for pr, h in now_open:
        if h in seen or not have(h): continue
        base = P.git("merge-base", tip, h).strip(); seen.append(h)
        if not base: continue
        if P.git("diff", "--name-only", "--diff-filter=A", base, h, "--", SHIPS).strip():
            try: r = Q.missing(P.REPO, base, h)
            except (Q.Unread, subprocess.TimeoutExpired) as e: say("results.log", f"LIST #{pr} {h[:10]} NOT-LOOKED: {str(e)[:160]}")
            else: say("results.log", f"LIST #{pr} {h[:10]} " + ("MISSING: " + "; ".join(f"{a} ({w})" for a, w in r) if r else "CLEAN"))
        if P.git("diff", "--name-only", base, h, "--", EN).strip(): todo.append([pr, h])
    st["seen"] = seen[-KEEP:]
    live = {h for _, h in now_open}
    if live: st["todo"] = todo = [x for x in todo if x[1] in live]      # replaced or closed: not worth a look
    run = st.get("running")
    if run:
        r = P.row_of(run["prefix"]); tag = r[2] if r else run["prefix"]; st["running"] = None
        if r and r[0] == "ended" and r[1] and all(rc is not None for rc, _ in r[1]):
            st["miss"] = 0; got = read_row(tag); m = got.get(run["tip"][:10])
            say("runs.log", f"ENDED {tag} main {run['tip'][:10]} " + (m if isinstance(m, str) else "CLEAN" if m == [] else "not read" if m is None else "RED: " + P.short(m, 9)))
            for pr, h in run["heads"]: say("results.log", f"WORDS #{pr} {h[:10]} {judge(m, got.get(h[:10]))} | {tag}")
        elif r and r[0] in ("ended", "notrun"):
            st["miss"] = st.get("miss", 0) + 1; again = st["miss"] < 3      # a row that never gives a result must not start for ever
            say("runs.log", f"NO-RESULT {tag} ({r[3] or 'a step has no end code'}): its changes " + ("go into the next row" if again else "are let go, the third time running"))
            if again: st["todo"] = [x for x in run["heads"] if not live or x[1] in live] + todo
        else:
            p = O.places(tag if r else None)
            if O.room(p, now) and (r or now - run["at"] < 600):
                st["running"] = run; print(f"RUNNING {tag}, {p[0]} free")
            elif dry: print(f"WOULD-STOP {tag}: {p}")
            else:
                if r and r[0] == "running": how = subprocess.run(["bash", O.RR + "/ec2-stop-started.sh", tag, "optional-gives-way"], capture_output=True, text=True, timeout=330)
                elif r: how = subprocess.run(["bash", O.RR + "/ec2-cancel-queued.sh", tag], capture_output=True, text=True, timeout=150, env={**os.environ, "L6_CANCEL_REASON": "optional-gives-way"})
                else: how = subprocess.run(["systemctl", "--user", "stop", run["unit"]], capture_output=True, text=True, timeout=60)
                say("runs.log", f"GAVE-WAY {tag}: free and waiting {p}; {((how.stdout + how.stderr).strip().splitlines() or ['no output'])[-1][:200]}")
                if r and P.row_of(run["prefix"])[0] == "running": st["running"] = run      # the store shows an end some minutes late
        if not dry: P.save("state.json", st)
        return 0
    if not todo: print("NOTHING-NEW")
    elif now - st.get("at", 0) < EVERY or P.picker_closed(): print("NOT-YET")
    else:
        p = O.places()
        if not p or p[0] < O.FREE or p[1]: print(f"NO-PLACE: free and waiting {p}, needs {O.FREE} free and none waiting")
        elif O.busy(now): print(O.busy(now))
        else:
            now_, st["todo"] = todo[:MAX], todo[MAX:]
            n = st.get("n", 0); prefix = "mw" + P.next_stem(n)[2:]; unit = f"optional-looks-{prefix}-{now}"; s = step([h for _, h in now_])
            print(f"{'WOULD-' if dry else ''}LAUNCH {prefix} at {tip[:10]} for {' '.join('#' + a for a, _ in now_)}, {p[0]} free")
            if dry: print(s); return 0
            st.update(running={"prefix": prefix, "tip": tip, "at": now, "unit": unit, "heads": now_}, n=n + 1, at=now); P.save("state.json", st)      # before the call: never twice
            out = os.path.join(P.STATE, prefix + ".out")
            subprocess.run(["systemd-run", "--user", "--collect", "--quiet", f"--unit={unit}", f"--setenv=SLOTPICK_TAGHINT={prefix} optional", "--setenv=L6_ENV_U=1",
                            "-p", "StandardOutput=append:" + out, "-p", "StandardError=append:" + out, "bash", P.ROWS, prefix, tip, s], stdin=subprocess.DEVNULL, timeout=60)
            P.log("runs.log", f"LAUNCH {prefix} {tip} for {' '.join('#' + a + ' ' + h[:10] for a, h in now_)}, {p[0]} free"); return 0
    if not dry: P.save("state.json", st)
    return 0


if __name__ == "__main__":
    sys.exit(tick("--dry" in sys.argv) if sys.argv[1:2] == ["tick"] else (print(__doc__), 2)[1])
