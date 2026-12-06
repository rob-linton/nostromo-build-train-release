#!/usr/bin/env python3
import sys, html, pathlib
OUT = pathlib.Path(sys.argv[1])
INK, INK2, LINE = "#191919", "#555555", "#666666"
FONT = 'font-family="Liberation Sans, DejaVu Sans, Arial, sans-serif"'
b = []
def t(x, y, s, size=9.6, anchor="middle", fill=INK, weight="normal"):
    b.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}">{html.escape(s)}</text>')
def box(x, y, w, h, title, lines, fill="#ffffff"):
    b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{LINE}" stroke-width="1"/>')
    t(x + w / 2, y + 15, title, 10.2, weight="bold")
    for i, s in enumerate(lines):
        t(x + w / 2, y + 28 + i * 11.5, s, 9.2, fill=INK2)
def band(y, h, labels):
    b.append(f'<rect x="4" y="{y}" width="692" height="{h}" rx="6" fill="#f4f5f7"/>')
    for x, label in labels:
        t(x, y + 14, label, 9.6, "start", INK2, "bold")
def arrow(x1, y1, x2, y2):
    b.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" stroke-width="1.3" marker-end="url(#a)"/>')
W, H = 700, 372
band(4, 84, [(150, "GitHub")])
band(98, 118, [(90, "Fleet box (12 cores): polling control loops"), (362, "untracked scripts; hand-offs are files and polls")])
band(226, 96, [(12, "Two 96-vCPU build hosts, 43 slots"), (362, "driven over ssh")])
X = [16 + i * 136 for i in range(5)]; BW = 124
# top row
box(X[0], 24, BW, 56, "1. Change pushed", ["pull-request head", "(40-hex commit)"])
box(X[2], 24, BW, 56, "Light required checks", ["detect changes, rustfmt,", "Flutter analyze"])
box(X[4], 24, BW, 56, "7. Squash merge", ["only if the head still", "matches the receipt"])
# middle row
my = 122
box(X[0], my, BW, 84, "2. Cover launcher", ["per head: script-gate", "arm, cover rows,", "feature-gated rows,", "tests for changed units"])
box(X[1], my, BW, 84, "3. Slot picker / mover", ["admits a row to a slot", "by host load; moves", "and cancels queued", "and stale rows"])
box(X[2], my, BW, 84, "4. Signer", ["grades every open head", "each round (23–40 min);", "writes a receipt and", "a queue line"])
box(X[3], my, BW, 84, "5. Union chain", ["builds the tree each", "queued squash would", "produce, in queue", "order; prunes"])
box(X[4], my, BW, 84, "6. Merge loop", ["receipt, signer re-check,", "holds, clean simulation,", "tree equality or", "union pass"])
# bottom row
box(X[0], 250, 3 * BW + 2 * 12, 60, "Rows: one detached job per slot", ["new worktree per row into a per-slot target directory; RAM-disk PostgreSQL;", "results read back by the signer through status files"])
box(X[3], 250, 2 * BW + 12, 60, "Merged-result (union) check", ["compile-level only: cargo check --tests,", "flutter analyze; tests are not re-run"])
# arrows
arrow(X[0] + BW / 2, 80, X[0] + BW / 2, my - 2)
arrow(X[0] + BW, my + 42, X[1] - 2, my + 42)
arrow(X[1] + BW / 2, my + 84, X[1] + BW / 2, 248)
arrow(X[2] + BW / 2, 250, X[2] + BW / 2, my + 86)
arrow(X[2] + BW / 2, 80, X[2] + BW / 2, my - 2)
arrow(X[2] + BW, my + 42, X[3] - 2, my + 42)
arrow(X[3] + BW / 2 - 10, my + 84, X[3] + BW / 2 - 10, 248)
arrow(X[3] + BW / 2 + 10, 250, X[3] + BW / 2 + 10, my + 86)
arrow(X[3] + BW, my + 42, X[4] - 2, my + 42)
arrow(X[4] + BW / 2, my, X[4] + BW / 2, 82)
t(8, 340, "Supervision (not in the merge path): lanes own and edit the scripts; the controller agent (XO) acts on them; the observer, a frontier-model", 9.4, "start", INK2)
t(8, 352, "session, reads the train every 30 minutes and directs the XO; the operator rules on capacity, cost and release trade-offs. Only scripts merge.", 9.4, "start", INK2)
t(8, 366, "Hold files and a hold label stop step 6. The integration (chat) branch has its own merge runner and batches up to four changes.", 9.4, "start", INK2)
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {FONT}>'
       f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>{"".join(b)}</svg>')
(OUT / "fig5-architecture.svg").write_text(svg, encoding="utf-8")
