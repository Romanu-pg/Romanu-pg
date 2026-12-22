#!/usr/bin/env python3
"""Render a theme-aware SVG from GitHub's contribution calendar.

No third-party Python packages, trackers, repository names, or commit content.
This script intentionally does not use a personal access token.
"""

from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOGIN = "Romanu-pg"
QUERY = """
query Calendar($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date weekday contributionCount contributionLevel }
        }
      }
    }
  }
}
"""
PALETTES = {
    "light": {
        "bg": "#FFFFFF", "ink": "#101828", "muted": "#475569",
        "line": "#DCE2EA", "accent": "#2459CF",
        "cells": ["#EEF1F5", "#C8D9F9", "#89AAED", "#4776D9", "#2459CF"],
    },
    "dark": {
        "bg": "#0D1117", "ink": "#F0F4FA", "muted": "#B4C0D0",
        "line": "#2B3747", "accent": "#79A5FF",
        "cells": ["#1C2736", "#23436F", "#315DA5", "#5385DF", "#8AB0FF"],
    },
}
LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def fetch_calendar(token):
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=364)).replace(hour=0, minute=0, second=0, microsecond=0)
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {
            "login": LOGIN, "from": start.isoformat(), "to": now.isoformat()
        }}).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "romanu-pg-profile-calendar",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            result = json.load(response)
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"GitHub API returned HTTP {err.code}; existing assets were preserved.") from None
    except urllib.error.URLError:
        raise RuntimeError("Could not reach GitHub; existing assets were preserved.") from None

    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL query failed; existing assets were preserved.")
    try:
        return result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    except (KeyError, TypeError):
        raise RuntimeError("Unexpected GitHub API response; existing assets were preserved.") from None


def validate(calendar):
    weeks = calendar["weeks"]
    if not isinstance(weeks, list) or not 1 <= len(weeks) <= 54:
        raise ValueError("Invalid calendar dimensions")
    seen = set()
    days = []
    for week in weeks:
        week_days = week["contributionDays"]
        if not 1 <= len(week_days) <= 7:
            raise ValueError("Invalid week")
        used_rows = set()
        for day in week_days:
            d = date.fromisoformat(day["date"])
            row = day["weekday"]
            number = day["contributionCount"]
            level = day["contributionLevel"]
            if (d in seen or row in used_rows or
                    type(row) is not int or row not in range(7) or
                    row != (d.weekday() + 1) % 7 or
                    type(number) is not int or number < 0 or level not in LEVELS):
                raise ValueError("Invalid contribution day")
            seen.add(d)
            used_rows.add(row)
            days.append((d, number))
    if not days:
        raise ValueError("No contribution days returned")
    if [d for d, _ in days] != sorted(seen):
        raise ValueError("Contribution days are not chronological")
    return weeks, days


def render(calendar, theme):
    weeks, days = validate(calendar)
    p = PALETTES[theme]
    first, last = days[0][0], days[-1][0]
    total = sum(count for _, count in days)
    step = min(20, 1090 / len(weeks))
    square = step - 4
    x0, y0 = 55, 135
    month_labels = []
    rects = []
    last_month = None
    last_label_x = -999
    for i, week in enumerate(weeks):
        x = x0 + i * step
        week_date = date.fromisoformat(week["contributionDays"][0]["date"])
        if week_date.month != last_month and x - last_label_x > 48:
            month_labels.append(
                f'<text x="{x:.1f}" y="121" fill="{p["muted"]}" font-size="14">{week_date.strftime("%b")}</text>'
            )
            last_label_x, last_month = x, week_date.month
        for day in week["contributionDays"]:
            y = y0 + day["weekday"] * 19
            level = LEVELS[day["contributionLevel"]]
            d = escape(day["date"])
            count = day["contributionCount"]
            rects.append(f'<rect x="{x:.1f}" y="{y}" width="{square:.1f}" height="15" rx="3" fill="{p["cells"][level]}"><title>{d}: {count} contributions</title></rect>')

    legend = "".join(
        f'<rect x="{1005 + i*23}" y="82" width="15" height="15" rx="3" fill="{color}"/>'
        for i, color in enumerate(p["cells"])
    )
    interval = f"{first.isoformat()} — {last.isoformat()}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" width="1200" height="300" role="img" aria-labelledby="title desc">
<title id="title">GitHub contribution activity</title>
<desc id="desc">{total:,} contributions in the period {interval}, based on the activity calendar returned by GitHub.</desc>
<style>text {{ font-family: Arial, Helvetica, sans-serif; }}</style>
<rect x="1" y="1" width="1198" height="298" rx="22" fill="{p['bg']}" stroke="{p['line']}" stroke-width="2"/>
<text x="55" y="52" font-size="29" font-weight="700" fill="{p['ink']}">GitHub activity</text>
<text x="55" y="83" font-size="18" fill="{p['muted']}">{total:,} contributions · {interval}</text>
<text x="990" y="74" font-size="12" fill="{p['muted']}">Less</text>
{legend}
<text x="1120" y="74" font-size="12" fill="{p['muted']}">More</text>
{''.join(month_labels)}
{''.join(rects)}
<text x="55" y="282" font-size="13" fill="{p['muted']}">Source: GitHub contribution calendar · Available aggregate activity</text>
</svg>
'''


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN unavailable. Existing assets were preserved.")
    calendar = fetch_calendar(token)
    # Render and validate both themes before changing either asset.
    outputs = {ROOT / "assets" / f"activity-{theme}.svg": render(calendar, theme)
               for theme in PALETTES}
    for path, svg in outputs.items():
        temp = path.with_suffix(".svg.tmp")
        temp.write_text(svg, encoding="utf-8")
    for path in outputs:
        path.with_suffix(".svg.tmp").replace(path)
    print("Contribution SVGs updated.")


if __name__ == "__main__":
    main()
