#!/usr/bin/env python3
"""Build an animated SVG heatmap from the public GitHub contribution calendar."""
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
import os
import re
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GH_USERNAME", "mostafa12762")
OUTPUT = Path("contrib-heatmap.svg")
COLORS = ["#151D28", "#123B46", "#176B65", "#21A995", "#56E0C5"]


class ContributionsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = []
        self.tips = {}
        self.tip_keys = []
        self.tip_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and attrs.get("data-date"):
            keys = (attrs.get("aria-labelledby") or "").split()
            self.cells.append({
                "date": attrs["data-date"],
                "level": int(attrs.get("data-level", "0")),
                "keys": keys,
            })
        if tag == "tool-tip":
            self.tip_keys = [attrs.get("id"), attrs.get("for")]
            self.tip_text = []

    def handle_data(self, data):
        if self.tip_keys:
            self.tip_text.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tip_keys:
            text = " ".join(" ".join(self.tip_text).split())
            for key in self.tip_keys:
                if key:
                    self.tips[key] = text
            self.tip_keys = []
            self.tip_text = []


def read_contributions():
    url = f"https://github.com/users/{USERNAME}/contributions"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; profile-heatmap/1.0)"})
    with urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")
    parser = ContributionsParser()
    parser.feed(html)
    if not parser.cells:
        raise RuntimeError("GitHub returned no contribution calendar cells")

    result = {}
    summary = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html, re.IGNORECASE)
    total = int(summary.group(1).replace(",", "")) if summary else None
    pattern = re.compile(r"^\s*(No|[\d,]+)\s+contributions?\b", re.IGNORECASE)
    for cell in parser.cells:
        label = next((parser.tips.get(key, "") for key in cell["keys"] if parser.tips.get(key)), "")
        match = pattern.match(label)
        count = (0 if match.group(1).lower() == "no" else int(match.group(1).replace(",", ""))) if match else (None if cell["level"] else 0)
        result[date.fromisoformat(cell["date"])] = (count, cell["level"])
    return result, total if total is not None else sum(count or 0 for count, _ in result.values())


def build_svg(calendar, total):
    end = max(calendar)
    start = end - timedelta(days=364)
    grid_start = start - timedelta(days=(start.weekday() + 1) % 7)
    grid_end = end + timedelta(days=(5 - end.weekday()) % 7)
    columns = (grid_end - grid_start).days // 7 + 1
    width = 66 + columns * 15 + 22
    height = 190
    days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    months = []
    month_seen = set()
    tiles = []
    for day_offset in range((grid_end - grid_start).days + 1):
        current = grid_start + timedelta(days=day_offset)
        column = day_offset // 7
        row = (current.weekday() + 1) % 7
        if current.month != (current - timedelta(days=1)).month and current.month not in month_seen:
            months.append(f'<text x="{66 + column * 15}" y="38" class="month">{current.strftime("%b")}</text>')
            month_seen.add(current.month)
        count, level = calendar.get(current, (0, 0))
        if current < start or current > end:
            level = 0
        title_text = f"Activity level {level} on {current:%b %d, %Y}" if count is None else f"{count} contribution{'s' if count != 1 else ''} on {current:%b %d, %Y}"
        title = escape(title_text)
        delay = min(column * 0.012, 0.72)
        tiles.append(
            f'<rect x="{66 + column * 15}" y="{48 + row * 15}" width="11" height="11" rx="3" '
            f'fill="{COLORS[max(0, min(level, 4))]}" style="animation:pop .55s ease-out {delay:.3f}s both">'
            f'<title>{title}</title></rect>'
        )
    month_labels = "".join(months)
    day_labels = "".join(
        f'<text x="14" y="{57 + row * 30}" class="weekday">{label}</text>'
        for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri"))
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">{total} GitHub contributions in the last year</title>
<desc id="desc">Animated contribution calendar for {escape(USERNAME)}, updated daily.</desc>
<style>
  .bg {{ fill: #0b1220; }} .border {{ fill: none; stroke: #26364a; }}
  .title {{ fill: #eef5ff; font: 600 15px 'Segoe UI', sans-serif; }}
  .muted {{ fill: #9aabc0; font: 11px 'Segoe UI', sans-serif; }}
  .month {{ fill: #c4d2e2; font: 11px 'Segoe UI', sans-serif; }}
  .weekday {{ fill: #8da0b5; font: 10px 'Segoe UI', sans-serif; }}
  rect {{ transform-box: fill-box; transform-origin: center; }}
  @keyframes pop {{ 0% {{ opacity: .25; transform: scale(.55); }} 70% {{ opacity: 1; transform: scale(1.12); }} 100% {{ opacity: 1; transform: scale(1); }} }}
  @media (prefers-reduced-motion: reduce) {{ rect {{ animation: none !important; }} }}
</style>
<rect class="bg" x="1" y="1" width="{width-2}" height="{height-2}" rx="14"/>
<rect class="border" x="1" y="1" width="{width-2}" height="{height-2}" rx="14"/>
<text x="18" y="25" class="title">{total} contributions in the last year</text>
<text x="{width-150}" y="25" class="muted">LIVE ACTIVITY · DAILY UPDATE</text>
{month_labels}
{day_labels}
{"".join(tiles)}
<text x="66" y="174" class="muted">Less</text>
{"".join(f'<rect x="{96+i*17}" y="162" width="11" height="11" rx="3" fill="{color}"/>' for i, color in enumerate(COLORS))}
<text x="188" y="174" class="muted">More</text>
<text x="{width-174}" y="174" class="muted">mostafa12762 · GitHub</text>
</svg>
"""


if __name__ == "__main__":
    data, total = read_contributions()
    OUTPUT.write_text(build_svg(data, total), encoding="utf-8")
    print(f"Wrote {OUTPUT} with {total} contributions.")
