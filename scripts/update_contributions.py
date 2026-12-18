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
COLORS = ["#10171B", "#10271B", "#0D4827", "#087D38", "#20C964"]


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
    left = 38
    step = 10
    tile = 8
    width = left + columns * step + 16
    height = 180
    active_days = sorted(
        day for day, (_, level) in calendar.items()
        if level > 0 and start <= day <= end
    )
    active_set = set(active_days)
    longest = 0
    run = 0
    previous = None
    for day in active_days:
        run = run + 1 if previous and day == previous + timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    cursor = end if end in active_set else (end - timedelta(days=1) if end - timedelta(days=1) in active_set else None)
    current_streak = 0
    while cursor and cursor in active_set:
        current_streak += 1
        cursor -= timedelta(days=1)
    average = total / 365
    months = []
    month_seen = set()
    tiles = []
    for day_offset in range((grid_end - grid_start).days + 1):
        current = grid_start + timedelta(days=day_offset)
        column = day_offset // 7
        row = (current.weekday() + 1) % 7
        month_key = (current.year, current.month)
        previous_day = current - timedelta(days=1)
        if (day_offset == 0 or current.day == 1) and month_key not in month_seen:
            months.append(f'<text x="{left + column * step}" y="44" class="month">{current.strftime("%b")}</text>')
            month_seen.add(month_key)
        count, level = calendar.get(current, (0, 0))
        if current < start or current > end:
            level = 0
        title_text = f"Activity level {level} on {current:%b %d, %Y}" if count is None else f"{count} contribution{'s' if count != 1 else ''} on {current:%b %d, %Y}"
        delay = min(column * 0.012, 0.72)
        tiles.append(
            f'<rect x="{left + column * step}" y="{51 + row * step}" width="{tile}" height="{tile}" rx="1.5" '
            f'fill="{COLORS[max(0, min(level, 4))]}" style="animation:pop .5s ease-out {delay:.3f}s both">'
            f'<title>{escape(title_text)}</title></rect>'
        )
    month_labels = "".join(months)
    day_labels = "".join(
        f'<text x="13" y="{57 + row * 20}" class="weekday">{label}</text>'
        for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri"))
    )
    legend_start = width - 103
    legend = "".join(
        f'<rect x="{legend_start + i * 11}" y="137" width="8" height="8" rx="1.5" fill="{color}"/>'
        for i, color in enumerate(COLORS)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">{total} GitHub contributions in the last year</title>
<desc id="desc">Animated terminal-style contribution calendar for {escape(USERNAME)}, updated daily.</desc>
<style>
  .outside {{ fill: #151b22; }}
  .panel {{ fill: #0b0f13; stroke: #d6d9dc; stroke-width: 1; }}
  .divider {{ stroke: #353b43; stroke-width: 1; }}
  .terminal-title {{ fill: #8795a4; font: 9px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .month {{ fill: #aab4bf; font: 8px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .weekday {{ fill: #9da8b2; font: 7px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .lead {{ fill: #45e783; font: 700 10px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .meta {{ fill: #c7d0d9; font: 8px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .muted {{ fill: #8995a0; font: 7px ui-monospace, SFMono-Regular, Consolas, monospace; }}
  rect {{ transform-box: fill-box; transform-origin: center; }}
  @keyframes pop {{ 0% {{ opacity: .2; transform: scale(.55); }} 70% {{ opacity: 1; transform: scale(1.15); }} 100% {{ opacity: 1; transform: scale(1); }} }}
  @media (prefers-reduced-motion: reduce) {{ rect {{ animation: none !important; }} }}
</style>
<rect class="outside" x="0" y="0" width="{width}" height="{height}"/>
<rect class="panel" x="1" y="1" width="{width-2}" height="{height-2}" rx="3"/>
<line class="divider" x1="2" y1="28" x2="{width-2}" y2="28"/>
<circle cx="16" cy="14" r="4" fill="#ff5f57"/><circle cx="31" cy="14" r="4" fill="#febc2e"/><circle cx="46" cy="14" r="4" fill="#28c840"/>
<text x="{width/2}" y="17" text-anchor="middle" class="terminal-title">{escape(USERNAME)} — contributions, last 12 months</text>
{month_labels}
{day_labels}
{"".join(tiles)}
<text x="32" y="145" class="lead">{total} contributions in the last year</text>
<text x="{legend_start-22}" y="144" class="muted">Less</text>{legend}<text x="{legend_start+62}" y="144" class="muted">More</text>
<text x="32" y="164" class="meta">current streak {current_streak}d · longest {longest}d · active days {len(active_days)} · {average:.2f}/day</text>
</svg>
"""


if __name__ == "__main__":
    data, total = read_contributions()
    OUTPUT.write_text(build_svg(data, total), encoding="utf-8")
    print(f"Wrote {OUTPUT} with {total} contributions.")
