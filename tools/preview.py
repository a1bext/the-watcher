"""Generate an exact, resolution-independent demo frame from the TUI layout."""

from html import escape
from pathlib import Path

from watcher.demo import DemoSource
from watcher.ui import BLOCKS, INK, PANEL, Dashboard

screen = Dashboard(DemoSource().warm(), demo=True).render(104, 22)
cell, line = 10, 25
left, top = 14, 55
width, height = screen.w * cell + 2 * left, screen.h * line + top + 14
elements = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
    f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
    '<title id="title">The Watcher · simulated Linux network traffic</title>',
    '<desc id="desc">A terminal dashboard showing traffic rates for eight '
    'applications, masked IP addresses and the latest new peer.</desc>',
    f'<rect width="{width}" height="{height}" rx="16" fill="{INK}"/>',
    f'<path d="M0 44 V16 Q0 0 16 0 H{width-16} Q{width} 0 {width} 16 V44 Z" fill="#192434"/>',
]
for n, color in enumerate(("#ff857f", "#efc46d", "#63d8b0")):
    elements.append(f'<circle cx="{25 + n * 20}" cy="22" r="5.5" fill="{color}"/>')
elements.append('<g font-family="DejaVu Sans Mono, Liberation Mono, monospace" font-size="16" xml:space="preserve">')
elements.append(f'<text x="{width // 2}" y="27" text-anchor="middle" font-size="14" fill="#b3c5da">./the-watcher --demo</text>')


def rect(x, y, w, h, fill):
    elements.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')


for row, bg in enumerate(screen.backgrounds):
    y = top + row * line
    if bg != INK:
        rect(left, y, width - 2 * left, line, bg)
    for span in screen.rows[row]:
        x = left + span.x * cell
        text = span.text
        if not text:
            continue
        if span.back:
            rect(x, y, cell * len(text), line, span.back)
        if set(text) <= set(BLOCKS + " "):
            for i, block in enumerate(text):
                if block in BLOCKS:
                    level = (BLOCKS.index(block) + 1) * 2.5
                    rect(x + i * cell, y + 22 - level, cell - 1, level, span.color)
        elif text[0] in "─━":
            rect(x, y + 12, cell * len(text), 1 if text[0] == "─" else 4, span.color)
        else:
            weight = "bold" if span.bold else "normal"
            elements.append(f'<text x="{x}" y="{y+18}" fill="{span.color}" font-weight="{weight}">'
                            f'{escape(text)}</text>')
elements.append("</g></svg>")
Path("docs/dashboard.svg").write_text("\n".join(elements) + "\n", encoding="utf-8")
