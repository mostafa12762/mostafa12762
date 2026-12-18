"""Build a refreshed contribution heatmap from GitHub's public calendar."""

import os
import re
from datetime import date, timedelta
from html import escape
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
USERNAME = os.environ.get("GH_USERNAME", "mostafa12762")
URL = "https://github.com/users/{}/contributions"
PALETTE = ["#132238", "#15364B", "#1B675F", "#26D9C1", "#8B7CFF"]
CELL, GAP, LEFT, RIGHT, TOP = 12, 3, 44, 24, 68
PITCH = CELL + GAP


def parse_count(text):
    match = re.match(r"^\\s*(No|[\\d,]+)\\s+contribution", text or "")
    if not match:
        return None
    return 0 if match.group(1) == "No" else int(match.group(1).replace(",", ""))


def fetch_days():
    response = requests.get(
        URL.format(USERNAME),
        headers={"User-Agent": f"Mozilla/5.0 (compatible; profile-art/1.0; +https://github.com/{USERNAME})",
                 "Accept": "text/html", "X-Requested-With": "XMLHttpRequest"},
        timeout=30,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    tooltips = {}
    for tip in soup.find_all("tool-tip"):
        count = parse_count(tip.get_text(" ", strip=True))
        if tip.get("for") and count is not None:
            tooltips[tip["for"]] = count

    today = date.today()
    days = []
    for cell in soup.select("td.ContributionCalendar-day"):
        iso = cell.get("data-date")
        if not iso:
            continue
        day = date.fromisoformat(iso)
        if day > today:
            continue
        count = tooltips.get(cell.get("id"))
        if count is None and cell.get("data-count") is not None:
            count = int(cell["data-count"])
        if count is None:
            sr = cell.find("span", class_="sr-only")
            count = parse_count(sr.get_text(" ", strip=True)) if sr else 0
        days.append({"date": day, "count": int(count or 0),
                     "level": int(cell.get("data-level") or 0)})
    if not days:
        raise RuntimeError("GitHub contribution calendar markup changed; no days were found")
    days.sort(key=lambda item: item["date"])
    return days


def render(days):
    first, last = days[0]["date"], days[-1]["date"]
    origin = first - timedelta(days=(first.weekday() + 1) % 7)
    weeks = ((last - origin).days // 7) + 1
    width = LEFT + weeks * PITCH - GAP + RIGHT
    grid_height = 7 * PITCH - GAP
    legend_y = TOP + grid_height + 28
    footer_y = legend_y + 30
    height = footer_y + 22
    total = sum(item["count"] for item in days)
    parts = [
        f'<rect width="{width}" height="{height}" rx="10" fill="#0d1117"/>',
        f'<path d="M0 10a10 10 0 0 1 10-10h{width-20}a10 10 0 0 1 10 10v28H0z" fill="#161b22"/>',
        f'<line x1="0" y1="38" x2="{width}" y2="38" stroke="#21262d"/>',
        '<circle cx="24" cy="19" r="6" fill="#ff5f56"/>',
        '<circle cx="46" cy="19" r="6" fill="#ffbd2e"/>',
        '<circle cx="68" cy="19" r="6" fill="#27c93f"/>',
        f'<text x="{width//2}" y="24" text-anchor="middle" font-size="13" fill="#8b949e">{escape(USERNAME)} — contributions, last 12 months</text>',
    ]
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        parts.append(f'<text x="36" y="{TOP+row*PITCH+CELL-2}" text-anchor="end" font-size="10" fill="#8b949e">{label}</text>')

    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    last_month, last_col = None, -3
    for week in range(weeks):
        week_day = origin + timedelta(days=week * 7)
        if week_day.month != last_month and week - last_col >= 3:
            parts.append(f'<text x="{LEFT+week*PITCH}" y="60" font-size="10" fill="#8b949e">{months[week_day.month-1]}</text>')
            last_month, last_col = week_day.month, week
        elif week_day.month != last_month:
            last_month = week_day.month

    for item in days:
        week = (item["date"] - origin).days // 7
        row = (item["date"].weekday() + 1) % 7
        x, y = LEFT + week * PITCH, TOP + row * PITCH
        level = min(max(item["level"], 0), len(PALETTE)-1)
        if item["count"] > 0 and level == 0:
            level = 1
        delay = week * 0.017 + row * 0.045
        plural = "" if item["count"] == 1 else "s"
        parts.append(
            f'<rect class="c" style="animation-delay:{delay:.3f}s" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" '
            f'fill="{PALETTE[level]}" stroke="#21262d" stroke-width=".5">'
            f'<title>{item["count"]} contribution{plural} on {item["date"].isoformat()}</title></rect>'
        )

    legend_width = 6 * 17 + 74
    legend_x = width - RIGHT - legend_width
    parts.append(f'<text x="{legend_x}" y="{legend_y+10}" font-size="11" fill="#8b949e">Less</text>')
    for index, color in enumerate(PALETTE):
        parts.append(f'<rect x="{legend_x+34+index*17}" y="{legend_y}" width="{CELL}" height="{CELL}" rx="2.5" fill="{color}" stroke="#21262d" stroke-width=".5"/>')
    parts.append(f'<text x="{legend_x+legend_width}" y="{legend_y+10}" text-anchor="end" font-size="11" fill="#8b949e">More</text>')
    parts.append(f'<text x="{LEFT}" y="{legend_y+10}" font-size="13" fill="#c9d1d9"><tspan fill="#26D9C1" font-weight="700">{total:,}</tspan> contributions in the last 12 months</text>')

    style = ("<style>@keyframes drop{from{opacity:0;transform:translateY(-9px)}to{opacity:1;transform:translateY(0)}}"
             ".c{animation:drop .5s ease-out both}"
             "@media (prefers-reduced-motion:reduce){.c{animation:none}}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{total} contributions in the last 12 months">{style}'
            f'<g font-family=\'ui-monospace, SFMono-Regular, Menlo, Consolas, "DejaVu Sans Mono", monospace\'>'
            f'{"".join(parts)}</g></svg>')


if __name__ == "__main__":
    output = ROOT / "contrib-heatmap.svg"
    output.write_text(render(fetch_days()), encoding="utf-8")
    print(f"Updated {output}")
