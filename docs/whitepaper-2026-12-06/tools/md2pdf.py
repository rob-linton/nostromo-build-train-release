#!/usr/bin/env python3
"""Render a Markdown paper to print-ready HTML, then to PDF with headless Chrome.
usage: md2pdf.py <paper.md> <out.pdf>"""
import sys, re, html, subprocess, pathlib
from markdown_it import MarkdownIt

src = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(sys.argv[2]).resolve()
text = src.read_text(encoding="utf-8")
md = MarkdownIt("commonmark", {"html": True, "typographer": False}).enable("table")
body = md.render(text)

def slug(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).lower()
    s = re.sub(r"[^a-z0-9 \-]", "", s).strip().replace(" ", "-")
    return re.sub(r"-+", "-", s)

seen = {}
def add_id(m):
    level, inner = m.group(1), m.group(2)
    s = slug(inner)
    n = seen.get(s, 0); seen[s] = n + 1
    if n: s = f"{s}-{n}"
    return f'<h{level} id="{s}">{inner}</h{level}>'
body = re.sub(r"<h([1-4])>(.*?)</h\1>", add_id, body, flags=re.S)
# wrap tables so wide ones can be styled
body = body.replace("<table>", '<div class="tw"><table>').replace("</table>", "</table></div>")
# reference entries: left-aligned, no stretched spacing around long URLs
body = re.sub(r"<p>(\[\d+\] )", r'<p class="ref">\1', body)

css = """
@page { size: A4; margin: 20mm 18mm 20mm 18mm; @bottom-center { content: counter(page); font-family: 'Liberation Sans',sans-serif; font-size: 8.5pt; color: #444; } }
html { font-size: 10.2pt; }
body { font-family: 'Liberation Serif','Noto Serif','DejaVu Serif',serif; line-height: 1.42; color: #111; margin: 0; }
h1 { font-size: 20pt; line-height: 1.2; margin: 0 0 6pt; text-align: center; }
h2 { font-size: 13.5pt; margin: 18pt 0 6pt; border-bottom: 0.6pt solid #888; padding-bottom: 2pt; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 13pt 0 4pt; break-after: avoid; }
h4 { font-size: 10.4pt; margin: 10pt 0 3pt; font-style: italic; break-after: avoid; }
p { margin: 0 0 6.5pt; text-align: justify; hyphens: auto; orphans: 3; widows: 3; }
ul, ol { margin: 0 0 6.5pt 0; padding-left: 16pt; }
li { margin-bottom: 2pt; }
code { font-family: 'Liberation Mono','DejaVu Sans Mono',monospace; font-size: 8.6pt; background: #f2f2f2; padding: 0 1.5pt; border-radius: 2pt; overflow-wrap: anywhere; }
pre { background: #f5f5f5; border: 0.5pt solid #ccc; padding: 6pt 8pt; font-size: 8.2pt; line-height: 1.3; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; }
.tw { margin: 6pt 0 9pt; }
table { border-collapse: collapse; width: 100%; font-family: 'Liberation Sans','DejaVu Sans',sans-serif; font-size: 8.3pt; line-height: 1.28; }
thead { display: table-header-group; }
th { text-align: left; border-top: 1pt solid #111; border-bottom: 0.7pt solid #111; padding: 3pt 5pt; vertical-align: bottom; background: #f0f0f0; }
td { border-bottom: 0.4pt solid #bbb; padding: 2.6pt 5pt; vertical-align: top; overflow-wrap: anywhere; }
tr { break-inside: avoid; }
blockquote { margin: 6pt 0 8pt; padding: 5pt 10pt; border-left: 2.5pt solid #777; background: #f6f6f6; break-inside: avoid; }
blockquote p { margin-bottom: 3pt; text-align: left; }
img { max-width: 100%; display: block; margin: 6pt auto 3pt; break-inside: avoid; }
a { color: #0b3d91; text-decoration: none; overflow-wrap: anywhere; }
hr { border: 0; border-top: 0.6pt solid #999; margin: 12pt 0; }
.abstract { margin: 10pt 22pt 12pt; font-size: 9.6pt; }
.meta { text-align: center; font-size: 9.6pt; color: #333; margin-bottom: 10pt; }
.meta p { text-align: center; }
p.ref { text-align: left; hyphens: none; font-size: 9.2pt; margin-bottom: 4.5pt; padding-left: 20pt; text-indent: -20pt; }
td:first-child, th:first-child { min-width: 34pt; }
th, td { hyphens: none; }
p.caption, .caption { font-family: 'Liberation Sans','DejaVu Sans',sans-serif; font-size: 8.4pt; color: #222; text-align: left; margin: 2pt 0 10pt; }
sup { font-size: 7pt; line-height: 0; }
"""
title = re.search(r"^# (.+)$", text, re.M)
doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{html.escape(title.group(1) if title else src.stem)}</title>
<base href="{src.parent.as_uri()}/"><style>{css}</style></head><body>{body}</body></html>"""
tmp = out.with_suffix(".print.html")
tmp.write_text(doc, encoding="utf-8")
cmd = ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
       f"--print-to-pdf={out}", tmp.as_uri()]
r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
print("chrome rc", r.returncode, r.stderr.strip()[-300:])
tmp.unlink()
