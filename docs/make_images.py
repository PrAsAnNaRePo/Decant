"""Regenerates the README images: `python3 docs/make_images.py`. Light and dark versions of the
architecture diagram and the logo. Transparent backgrounds so they sit on GitHub's own."""
from pathlib import Path
OUT = Path(__file__).parent
FONT = "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

THEMES = {
    "light": dict(text="#191c17", soft="#4e5549", faint="#62695b", node="#1b1f1a", node_text="#eef0e6",
                  node_sub="#aab0a1", ext="#757c6c", band="#f1f2eb", band_line="#d2d5c5", store="#ffffff",
                  store_line="#c3c7b6", arrow="#3e4a36"),
    "dark": dict(text="#e6e8df", soft="#b4baab", faint="#959b8b", node="#e7e8dd", node_text="#191c17",
                 node_sub="#4e5549", ext="#8b917f", band="#171b16", band_line="#30362c", store="#0f120e",
                 store_line="#3a4134", arrow="#b4baab"),
}

MARK = '''<path d="M3 7.5h11.5c4.6 0 7.6 2.3 8.9 6.2" stroke="{c}" stroke-width="2" stroke-linecap="round"/>
<path d="M3 13.5h10" stroke="{c}" stroke-width="2" stroke-linecap="round" opacity=".55"/>
<path d="M3 19.5h6.5" stroke="{c}" stroke-width="2" stroke-linecap="round" opacity=".3"/>
<path d="M24.1 16.4c1.7 2.4 2.6 3.8 2.6 5.1a2.7 2.7 0 0 1-5.4 0c0-1.3.9-2.7 2.8-5.1Z" fill="{c}"/>'''


def node(t, x, y, w, title, sub, kind):
    h = 64
    if kind == "decant":
        box = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{t["node"]}"/>'
        tc, sc = t["node_text"], t["node_sub"]
    elif kind == "store":
        box = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{t["store"]}" stroke="{t["store_line"]}"/>'
        tc, sc = t["text"], t["faint"]
    else:  # outside Decant: yours
        box = (f'<rect x="{x+.75}" y="{y+.75}" width="{w-1.5}" height="{h-1.5}" rx="4" fill="none" '
               f'stroke="{t["ext"]}" stroke-width="1.5" stroke-dasharray="5 4"/>')
        tc, sc = t["text"], t["faint"]
    cx = x + w / 2
    return (box + f'<text x="{cx}" y="{y+28}" text-anchor="middle" font-size="15" font-weight="600" fill="{tc}">{title}</text>'
            f'<text x="{cx}" y="{y+47}" text-anchor="middle" font-size="12" fill="{sc}">{sub}</text>')


def arrow(t, x1, y1, x2, y2, both=False):
    start = ' marker-start="url(#head)"' if both else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["arrow"]}" stroke-width="1.5" '
            f'stroke-linecap="round" marker-end="url(#head)"{start}/>')


def label(t, x, y, text, anchor="start"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="11.5" fill="{t["soft"]}">{text}</text>'


def architecture(t):
    W, H = 960, 540
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">',
         f'<title>How Decant works</title>',
         f'<defs><marker id="head" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
         f'orient="auto-start-reverse"><path d="M1.5 1.5 8.5 5 1.5 8.5" fill="none" stroke="{t["arrow"]}" '
         f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>']
    # Row 1: traffic
    p += [node(t, 40, 40, 200, "Your app", "OpenAI or Anthropic SDK", "ext"),
          node(t, 380, 40, 200, "Gateway", "records every call", "decant"),
          node(t, 720, 40, 200, "Model provider", "OpenAI, Anthropic, local", "ext"),
          arrow(t, 248, 72, 372, 72, both=True), label(t, 310, 62, "same API", "middle"),
          arrow(t, 588, 72, 712, 72, both=True), label(t, 650, 62, "forwarded", "middle")]
    # Row 2: storage band
    p += [f'<rect x="40" y="178" width="880" height="128" rx="6" fill="{t["band"]}" stroke="{t["band_line"]}"/>',
          label(t, 60, 200, "Storage"),
          node(t, 60, 216, 410, "ClickHouse", "traces, payloads, judge grades", "store"),
          node(t, 490, 216, 410, "Postgres", "projects, keys, rules, datasets", "store"),
          arrow(t, 480, 112, 480, 170), label(t, 492, 145, "writes traces, checks keys")]
    # Row 3: the app and grading
    p += [node(t, 40, 380, 170, "Web UI", "evals, datasets", "decant"),
          node(t, 270, 380, 200, "Backend", "API for the web UI", "decant"),
          node(t, 530, 380, 180, "Scheduler", "grades waiting traces", "decant"),
          node(t, 760, 380, 160, "Judge", "d1-2B model", "decant"),
          arrow(t, 218, 412, 262, 412),
          arrow(t, 370, 372, 370, 314, both=True), label(t, 382, 347, "reads and writes"),
          arrow(t, 620, 372, 620, 314, both=True), label(t, 632, 347, "traces in, grades out"),
          arrow(t, 718, 412, 752, 412, both=True)]
    # Output
    p += [arrow(t, 370, 452, 370, 488),
          f'<text x="370" y="512" text-anchor="middle" font-size="13" font-weight="600" fill="{t["text"]}">JSONL datasets for fine-tuning</text>']
    # Legend
    p += [f'<rect x="760" y="497" width="14" height="14" rx="2" fill="{t["node"]}"/>', label(t, 782, 508, "Decant"),
          f'<rect x="845.75" y="497.75" width="12.5" height="12.5" rx="2" fill="none" stroke="{t["ext"]}" stroke-width="1.5" stroke-dasharray="3 2.5"/>',
          label(t, 866, 508, "Yours")]
    p.append("</svg>")
    return "\n".join(p)


for name, t in THEMES.items():
    (OUT / f"architecture-{name}.svg").write_text(architecture(t))
    (OUT / f"logo-{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 28" width="96" height="84" fill="none">'
        f'<title>Decant</title>{MARK.format(c=t["text"])}</svg>')
print("written:", ", ".join(sorted(p.name for p in OUT.glob("*.svg"))))
