#!/usr/bin/env python3
"""Static print figures (SVG) for the build-train white paper, from the measured CSV tables."""
import csv, math, sys, pathlib, html
DATA = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2])
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#555555", "#dddddd"
FONT = "font-family=\"Liberation Sans, DejaVu Sans, Arial, sans-serif\""
def rows(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))
def esc(s): return html.escape(str(s))
def text(x, y, s, size=11, anchor="start", fill=INK, weight="normal", rot=None):
    t = f' transform="rotate({rot} {x} {y})"' if rot is not None else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}"{t}>{esc(s)}</text>'
def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" {FONT}><rect width="{w}" height="{h}" fill="#ffffff"/>{"".join(body)}</svg>'
def col(x, y, w, h, fill, r=2.5):
    # column with rounded top, square base
    if h <= 0: return ""
    r = min(r, w / 2, h)
    return (f'<path d="M{x:.2f},{y+h:.2f} L{x:.2f},{y+r:.2f} Q{x:.2f},{y:.2f} {x+r:.2f},{y:.2f} L{x+w-r:.2f},{y:.2f} '
            f'Q{x+w:.2f},{y:.2f} {x+w:.2f},{y+r:.2f} L{x+w:.2f},{y+h:.2f} Z" fill="{fill}"/>')
def hbar(x, y, w, h, fill, r=4):
    if w <= 0: return ""
    r = min(r, h / 2, w)
    return (f'<path d="M{x:.2f},{y:.2f} L{x+w-r:.2f},{y:.2f} Q{x+w:.2f},{y:.2f} {x+w:.2f},{y+r:.2f} L{x+w:.2f},{y+h-r:.2f} '
            f'Q{x+w:.2f},{y+h:.2f} {x+w-r:.2f},{y+h:.2f} L{x:.2f},{y+h:.2f} Z" fill="{fill}"/>')

# ---- Figure 1: merges to main per day, by route
r = rows("merges_per_day.csv")[1:]
days = [(a[0], int(a[2]), int(a[3]), int(a[4])) for a in r]
W, H, L, R, T, B = 700, 300, 46, 12, 46, 44
pw, ph = W - L - R, H - T - B
ymax = 300
b = [text(L, 16, "Changes merged to the main branch per day, 6 Oct to 6 Dec 2026", 12.5, weight="bold"),
     f'<rect x="{L}" y="24" width="10" height="10" fill="{BLUE}"/>', text(L + 14, 33, "merged by another route (hand, earlier trains)", 10.5, fill=INK2),
     f'<rect x="{L+262}" y="24" width="10" height="10" fill="{ORANGE}"/>', text(L + 276, 33, "merged by the current train's merge loop (from 1 Dec)", 10.5, fill=INK2)]
for v in range(0, ymax + 1, 50):
    y = T + ph - v / ymax * ph
    b.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
    b.append(text(L - 6, y + 3.5, v, 10, "end", INK2))
slot = pw / len(days); bw = slot - 2
for i, (d, tot, loop, other) in enumerate(days):
    x = L + i * slot + 1
    ho = other / ymax * ph; hl = loop / ymax * ph
    if loop:
        b.append(f'<rect x="{x:.2f}" y="{T+ph-ho:.2f}" width="{bw:.2f}" height="{ho:.2f}" fill="{BLUE}"/>')
        b.append(col(x, T + ph - ho - hl - (1.5 if ho else 0), bw, hl, ORANGE))
    else:
        b.append(col(x, T + ph - ho, bw, ho, BLUE))
    if d[8:] in ("06", "13", "20", "27") or d in ("2026-12-04",) or i == 0:
        if d != "2026-12-04" and not (i == 0 and d[8:] != "06"):
            b.append(text(x + bw / 2, T + ph + 14, f"{int(d[8:])} {['','','','','','','','','','','Oct','Nov','Dec'][int(d[5:7])]}", 10, "middle", INK2))
peak = max(days, key=lambda t: t[1]); pi = days.index(peak)
b.append(text(L + pi * slot + slot / 2, T + ph - peak[1] / ymax * ph - 5, f"{peak[1]}", 10, "middle"))
lo = [i for i, t in enumerate(days) if "2026-10-19" <= t[0] <= "2026-10-25"]
x0 = L + lo[0] * slot; x1 = L + (lo[-1] + 1) * slot
b.append(text((x0 + x1) / 2, T + ph - 30, "19–25 Oct:", 9.5, "middle", INK2)); b.append(text((x0 + x1) / 2, T + ph - 18, "45 merges", 9.5, "middle", INK2))
b.append(text(L, H - 6, "Source: first-parent history of main (n = 4,249 merges); merge-loop attribution from the loop's own log. Days in AEDT.", 9, fill=INK2))
(OUT / "fig1-merges-per-day.svg").write_text(svg(W, H, b), encoding="utf-8")

# ---- Figure 2: lead time by week (head commit -> merged), median and p90, log axis
r = rows("lead_time_by_week.csv")[1:]
wk = [(a[0], int(a[1]), float(a[10]), float(a[12])) for a in r]
W, H, L, R, T, B = 700, 300, 50, 70, 46, 46
pw, ph = W - L - R, H - T - B
lo_, hi_ = math.log10(0.05), math.log10(60)
def Y(v): return T + ph - (math.log10(v) - lo_) / (hi_ - lo_) * ph
def X(i): return L + (i + 0.5) * pw / len(wk)
b = [text(L, 16, "Time from a change's last commit to its merge on main, by week (hours, log scale)", 12.5, weight="bold"),
     f'<line x1="{L}" x2="{L+18}" y1="29" y2="29" stroke="{BLUE}" stroke-width="2"/>', text(L + 23, 33, "median", 10.5, fill=INK2),
     f'<line x1="{L+80}" x2="{L+98}" y1="29" y2="29" stroke="{ORANGE}" stroke-width="2"/>', text(L + 103, 33, "90th percentile", 10.5, fill=INK2)]
for v in (0.1, 0.3, 1, 3, 10, 30):
    b.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
    b.append(text(L - 6, Y(v) + 3.5, f"{v:g} h", 10, "end", INK2))
for k, c in ((2, BLUE), (3, ORANGE)):
    pts = " ".join(f"{X(i):.1f},{Y(t[k]):.1f}" for i, t in enumerate(wk))
    b.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, t in enumerate(wk):
        b.append(f'<circle cx="{X(i):.1f}" cy="{Y(t[k]):.1f}" r="4" fill="{c}" stroke="#ffffff" stroke-width="2"/>')
    b.append(text(X(len(wk) - 1) + 9, Y(wk[-1][k]) + 4, f"{wk[-1][k]:g} h", 10.5))
mon = ['','','','','','','','','','','Oct','Nov','Dec']
for i, t in enumerate(wk):
    b.append(text(X(i), T + ph + 14, f"{int(t[0][8:])} {mon[int(t[0][5:7])]}", 10, "middle", INK2))
    b.append(text(X(i), T + ph + 26, f"n={t[1]}", 9, "middle", INK2))
# selective labels: the two worst weeks' p90 and the 23 Nov median
for i, t in enumerate(wk):
    if t[0] in ("2026-11-23", "2026-10-26"):
        b.append(text(X(i), Y(t[3]) - 8, f"{t[3]:g} h", 10, "middle"))
    if t[0] == "2026-11-23":
        b.append(text(X(i), Y(t[2]) + 16, f"{t[2]:g} h", 10, "middle"))
b.append(text(L, H - 4, "Weeks start Monday (AEDT). Source: GitHub pull-request records for 4,214 changes merged to main.", 9, fill=INK2))
(OUT / "fig2-lead-time-by-week.svg").write_text(svg(W, H, b), encoding="utf-8")

# ---- Figures 3 and 4: horizontal bars
def hbars(fname, title, items, unit, note, valfmt, wlabel=268):
    rh = 26
    W, T, B, R = 700, 30, 26, 60
    H = T + rh * len(items) + B
    L = wlabel
    pw = W - L - R
    mx = max(v for _, v, _ in items)
    b = [text(8, 16, title, 12.5, weight="bold")]
    for i, (lab, v, extra) in enumerate(items):
        y = T + i * rh
        b.append(text(L - 8, y + 16, lab, 10.5, "end"))
        b.append(hbar(L, y + 5, v / mx * pw, 15, BLUE))
        b.append(text(L + v / mx * pw + 6, y + 16.5, valfmt(v, extra), 10.5))
    b.append(f'<line x1="{L}" x2="{L}" y1="{T}" y2="{T + rh*len(items)}" stroke="#999999" stroke-width="1"/>')
    b.append(text(8, H - 7, note, 9, fill=INK2))
    (OUT / fname).write_text(svg(W, H, b), encoding="utf-8")

r = rows("slot_hours_by_what_tested.csv")[1:]
names = {"open on 6 Dec, superseded commit": "Change still open: a commit since replaced",
         "no change number in the row name": "Lane and release rows (no change number)",
         "merged change, the commit that merged": "Merged change: the commit that merged",
         "merged change, an earlier (superseded) commit": "Merged change: an earlier, replaced commit",
         "open on 6 Dec, current commit": "Change still open: its current commit",
         "merged-result tree": "Merged-result (union) check",
         "closed without merging": "Change closed without merging"}
items = []
for a in r:
    lab = names.get(a[0], "Change not in the data pull")
    items.append((lab, float(a[1]), a[2]))
hbars("fig3-slot-hours-by-what-tested.svg", "Where build-machine time went, by what the row tested (share of slot-hours, 28-hour sample)", items, "h",
      "n = 3,013 finished rows, 1,022 slot-hours, 1 Dec 23:01Z to 3 Dec 03:11Z; change state read on 6 Dec.",
      lambda v, e: e)
r = rows("union_outcomes_by_kind.csv")
allrow = r[1]
labs = ["Cancelled (tree no longer a queued result, or stopped)", "Failed (red)", "Passed (green)", "Still pending when read", "Replaced by a relaunch (no outcome kept)"]
items = []
for lab, cell in zip(labs, allrow[2:]):
    n = int(cell.split(" ")[0]); items.append((lab, n, cell.split("(")[1].rstrip(")")))
items.sort(key=lambda t: -t[1])
hbars("fig4-union-outcomes.svg", "Outcome of merged-result (union) check launches, 1 to 6 Dec 2026", items, "",
      "n = 592 launches (main and integration branches). A relaunch overwrites the earlier verdict file.",
      lambda v, e: f"{v/592*100:.1f}%" if v < 6 else f"{v/592*100:.0f}%", wlabel=300)
print("ok", [p.name for p in OUT.glob("*.svg")])
