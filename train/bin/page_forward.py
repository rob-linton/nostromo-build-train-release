#!/usr/bin/env python3
"""page_forward.py: send the build-train watchdog's PAGE alerts to Slack through the observer broker (one pass, --once).

Reads the ALERTS.jsonl lines added since the last pass. A PAGE alert on its first raise (raised, not yet sent, not
cleared since) gets one slack_send to example-build-alerts: "🛰️ TRAIN PAGE: <ts> <id> <message>". Warn and info
are never sent. A failed send stays pending and is tried again next pass; a clear forgets the id, so a new raise is sent.
At most 6 page posts in any rolling hour; then ONE "more train pages are open" line, and pages held back are recorded
"not sent" (hourly cap), never retried. The broker URL must be loopback, else nothing is read or sent. Redirects and
env proxies are off. --test-line TEXT posts "🛰️ TRAIN PAGE: TEXT" once (id ROUTE-TEST) and leaves the state alone.
Each outcome is appended to ALERTS.jsonl: {"event": "page-forward", "id", "result": "sent"|"not sent", "reason", "ts"}.
The broker token is read from ${OBSERVER_TERM_DIR:-~/.observer-term}/token into the Authorization header only: never
printed, logged or written. No second credential, no bot-token fallback. First pass (no state file): the whole file is
replayed; a page still open and raised over PAGE_FORWARD_BACKFILL_S (3600) ago is recorded "not sent", not tried.
Env: PAGE_FORWARD_ALERTS, PAGE_FORWARD_STATE, PAGE_FORWARD_BACKFILL_S, TRAIN_V3_STATE, OBSERVER_TERM_DIR,
OBSERVER_TERM_BROKER_URL (default http://127.0.0.1:8910; "/mcp" is added).
"""
import argparse
import fcntl
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

STATE_DIR = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))
ALERTS = os.environ.get("PAGE_FORWARD_ALERTS") or os.path.join(STATE_DIR, "ALERTS.jsonl")
STATE = os.environ.get("PAGE_FORWARD_STATE") or os.path.join(STATE_DIR, "page-forward.state.json")
BACKFILL_S = int(os.environ.get("PAGE_FORWARD_BACKFILL_S", "3600"))
CHANNEL = "example-build-alerts"
TEXT_MAX = 300
TIMEOUT_S = 20
CAP_N, CAP_S = 6, 3600   # at most 6 page posts in any rolling hour, then one cap line
CAP_TEXT = "🛰️ TRAIN PAGE: more train pages are open: see the status page"
LOCAL_HOSTS = ("127.0.0.1", "::1", "localhost")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):   # urllib would carry the Authorization header to the redirect target
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)   # no env proxy sees the token


def log(msg):
    print(f"page-forward: {msg}", file=sys.stderr, flush=True)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def broker_url():
    return (os.environ.get("OBSERVER_TERM_BROKER_URL") or "http://127.0.0.1:8910").rstrip("/") + "/mcp"


def read_token():
    d = os.environ.get("OBSERVER_TERM_DIR") or os.path.expanduser("~/.observer-term")
    with open(os.path.join(d, "token")) as fh:
        return fh.read().strip()


def mcp_call(url, tok, tool, arguments):
    """The client of nostromo-tick-write.py mcp_call(): initialize, notifications/initialized, tools/call.
    Returns the tools/call JSON-RPC reply (a dict)."""
    def post(body, sid=None):
        h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json",
             "Accept": "application/json, text/event-stream"}
        if sid:
            h["Mcp-Session-Id"] = sid
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
        with OPENER.open(req, timeout=TIMEOUT_S) as resp:
            raw, sid2 = resp.read().decode(), resp.headers.get("mcp-session-id") or ""
        ds = [ln[6:] for ln in raw.splitlines() if ln.startswith("data: ") and ln[6:].strip()]
        m = re.search(r"\{.*\}", ds[-1] if ds else raw, re.S)
        return (json.loads(m.group(0)) if m else {}), sid2

    _, sid = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                              "clientInfo": {"name": "train-page-forward", "version": "1"}}})
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    r, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": tool, "arguments": arguments}}, sid)
    return r


def page_text(a):
    msg = " ".join(str(a.get("message") or "").split())
    if len(msg) > TEXT_MAX:
        msg = msg[:TEXT_MAX - 3].rstrip() + "..."
    return f"🛰️ TRAIN PAGE: {a.get('ts')} {a.get('id')} {msg}"


def send(text):
    """None when Slack took the message, else the reason it did not (never containing the token or headers)."""
    url, tok = broker_url(), ""
    try:
        if (urllib.parse.urlsplit(url).hostname or "") not in LOCAL_HOSTS:
            return "broker URL is not local"   # refused before the token is read: no connection is made
        tok = read_token()
        if not tok:
            return "the broker token file is empty"
        r = mcp_call(url, tok, "slack_send", {"channel": CHANNEL, "text": text})
        if r.get("error"):
            why = f"broker rpc error {r['error'].get('code')}: {r['error'].get('message')}"
        else:
            res = r.get("result") or {}
            txt = ((res.get("content") or [{}])[0] or {}).get("text") or ""
            try:
                body = json.loads(txt)
            except ValueError:
                body = {}
            if not res.get("isError") and isinstance(body, dict) and body.get("ok") is True:
                return None
            why = f"slack_send not ok: {(body.get('error') if isinstance(body, dict) else None) or txt or 'empty reply'}"
    except urllib.error.HTTPError as e:
        why = f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001  any failure is a "not sent" with its reason, retried next pass
        why = f"{type(e).__name__}: {e}"
    why = why.replace(tok, "<token>") if tok else why   # scrub first, then trim: no fragment survives the cut
    return " ".join(why.split())[:200]


def load_state():
    try:
        with open(STATE) as fh:
            return json.load(fh), False
    except FileNotFoundError:
        return {"offset": 0, "ino": None, "open": {}}, True


def save_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(st, fh, sort_keys=True, indent=1)
    os.replace(tmp, STATE)


def record(aid, result, reason, now):
    msg = f"sent to #{CHANNEL}" if result == "sent" else f"not sent: {reason}"
    with open(ALERTS, "a") as fh:
        fh.write(json.dumps({"event": "page-forward", "id": aid, "result": result, "reason": reason, "severity": "page",
                             "message": msg, "t": int(now), "ts": iso(now)}, sort_keys=True) + "\n")
    log(f"{aid}: {msg}")


def read_new(st):
    """The complete lines appended since the last pass (a half-written last line waits for the next pass)."""
    s = os.stat(ALERTS)
    if st.get("ino") != s.st_ino or s.st_size < st.get("offset", 0):
        st["offset"], st["ino"] = 0, s.st_ino   # a new or shorter file: read it from its start
    with open(ALERTS, "rb") as fh:
        fh.seek(st["offset"])
        data = fh.read()
    data = data[:data.rfind(b"\n") + 1]
    st["offset"] += len(data)
    out = []
    for ln in data.decode("utf-8", "replace").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def one_pass(dry):
    st, first = load_state()
    opened = st.setdefault("open", {})
    for r in read_new(st):
        ev, aid = r.get("event"), r.get("id")
        if ev == "alert" and r.get("severity") == "page" and aid not in opened:
            opened[aid] = {"ts": r.get("ts"), "t": r.get("t"), "message": r.get("message"), "status": "pending"}
        elif ev == "clear" and aid in opened:
            if opened.pop(aid)["status"] == "pending" and not first:
                log(f"{aid}: cleared before it was sent")
    now = time.time()
    if first:
        for aid, a in opened.items():
            if a["status"] == "pending" and now - (a.get("t") or 0) > BACKFILL_S:
                a["status"] = "skipped"
                if dry:
                    print(f"DRY would skip (open since {a.get('ts')}, before the first pass): {aid}")
                else:
                    record(aid, "not sent", f"open since {a.get('ts')}, before the forwarder's first pass", now)
    if not dry:
        save_state(st)
    failed = None
    for aid, a in opened.items():
        if a["status"] != "pending":
            continue
        if dry:
            print(f"DRY would send: {page_text(dict(a, id=aid))}")
            continue
        now = time.time()
        st["sends"] = [t for t in st.get("sends", []) if now - t < CAP_S]
        if len(st["sends"]) >= CAP_N and not failed:
            if now - st.get("cap_line_t", 0) >= CAP_S:   # one cap line, then nothing until the hour has rolled
                cw = send(CAP_TEXT)
                if cw is None:
                    st["cap_line_t"] = now
                else:
                    failed = cw   # the rest of this pass waits for the next one
                record("HOURLY-CAP", "sent" if cw is None else "not sent", cw, now)
            a["status"] = "capped"   # not retried: it stays on the status page
            record(aid, "not sent", "hourly cap", now)
            save_state(st)
            continue
        why = (f"not tried: an earlier send this pass failed ({failed})" if failed
               else send(page_text(dict(a, id=aid))))
        if why is None:
            a["status"] = "sent"
            a.pop("reason", None)
            st["sends"].append(time.time())
            record(aid, "sent", None, time.time())
        else:
            failed = failed or why
            log(f"{aid}: send failed, retry next pass: {why}")
            if a.get("reason") != why:   # one line per new reason, not one a minute while the broker is down
                a["reason"] = why
                record(aid, "not sent", why, time.time())
        save_state(st)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Forward watchdog PAGE alerts to Slack (one pass).")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="one pass, then exit")
    mode.add_argument("--test-line", metavar="TEXT", help='post "🛰️ TRAIN PAGE: TEXT" once; dedupe/cap state untouched')
    ap.add_argument("--dry", action="store_true", help="print what would be sent; send and write nothing")
    a = ap.parse_args()
    if a.test_line is not None and a.dry:
        print(f"DRY would post: 🛰️ TRAIN PAGE: {a.test_line}")
        return 0
    if a.test_line is not None:
        why = send(f"🛰️ TRAIN PAGE: {a.test_line}")
        record("ROUTE-TEST", "sent" if why is None else "not sent", why, time.time())
        print("sent" if why is None else f"not sent: {why}")
        return 0 if why is None else 1
    if not os.path.exists(ALERTS):
        log(f"no alerts file at {ALERTS}: nothing to do")
        return 0
    if a.dry:
        return one_pass(True)
    with open(STATE + ".lock", "a") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("another pass holds the lock: skipping this one")
            return 0
        return one_pass(a.dry)


if __name__ == "__main__":
    sys.exit(main())
