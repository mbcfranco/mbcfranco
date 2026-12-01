#!/usr/bin/env python3
"""Animate a green snake across Marcelo Franco's GitHub contribution calendar.

The snake starts off the left edge with one square, eats every contribution day in date order and
grows one square per day. Eaten days go back to the empty colour. Plain SVG with CSS keyframes, no
text and no script, so it plays inside a GitHub profile README.

Run it as the account owner (`gh auth login`), not from a GitHub Action: the Action token only sees
the public calendar, so the private days would be missing.

    python3 scripts/contribution_snake.py assets mbcfranco
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import deque
from datetime import date
from pathlib import Path

CELL = 11
GAP = 4
STEP = CELL + GAP
RADIUS = 2
HEAD_RADIUS = 4
BODY_RADIUS = 3.5
APPROACH = 3  # squares outside the left edge where the snake starts
STEP_MS = 85  # one square of movement
HOLD = 10  # frames the full snake stays on the emptied calendar
RESET_MS = 900  # fade the snake out and refill the calendar before looping

LIGHT_LEVELS = ("#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329")
DARK_LEVELS = ("#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364")
LIGHT_BORDER = "#1f23280d"
DARK_BORDER = "#0104090d"
SNAKE_LIGHT = "#2da44e"
SNAKE_DARK = "#3fb950"
HALO_LIGHT = "#ffffff"
HALO_DARK = "#0d1117"

LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
            weekday
          }
        }
      }
    }
  }
}
"""

# body (head first), days already eaten
Frame = tuple[list[tuple[int, int]], frozenset[tuple[int, int]]]


def fetch_calendar(username: str) -> dict[tuple[int, int], tuple[int, str]]:
    """Return (row, col) -> (level, date) for the calendar the owner sees."""
    raw = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"login={username}"],
        text=True,
    )
    weeks = json.loads(raw)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    today = date.today().isoformat()
    cells: dict[tuple[int, int], tuple[int, str]] = {}
    for col, week in enumerate(weeks):
        for day in week["contributionDays"]:
            if day["date"] > today:
                continue
            level = LEVELS.get(day["contributionLevel"], 1 if day["contributionCount"] else 0)
            cells[(day["weekday"], col)] = (level, day["date"])
    if not cells:
        raise SystemExit("GitHub returned a contribution graph with no days.")
    return cells


def bfs(
    grid: set[tuple[int, int]],
    start: tuple[int, int],
    goal: tuple[int, int],
    blocked: set[tuple[int, int]],
) -> list[tuple[int, int]] | None:
    if start == goal:
        return [start]
    queue: deque[tuple[int, int]] = deque([start])
    previous: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    while queue:
        row, col = queue.popleft()
        for nxt in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
            if nxt not in grid or nxt in previous or nxt in blocked:
                continue
            previous[nxt] = (row, col)
            if nxt == goal:
                path = [nxt]
                cursor: tuple[int, int] | None = (row, col)
                while cursor is not None:
                    path.append(cursor)
                    cursor = previous[cursor]
                path.reverse()
                return path
            queue.append(nxt)
    return None


def next_step(
    grid: set[tuple[int, int]],
    head: tuple[int, int],
    goal: tuple[int, int],
    body: list[tuple[int, int]],
) -> tuple[int, int]:
    blocked = set(body)
    blocked.discard(head)
    if len(body) > 1:
        blocked.discard(body[-1])
    path = bfs(grid, head, goal, blocked) or bfs(grid, head, goal, set())
    if not path or len(path) < 2:
        raise SystemExit(f"No path from {head} to {goal}.")
    return path[1]


def play(cells: dict[tuple[int, int], tuple[int, str]]) -> list[Frame]:
    grid = set(cells)
    foods = sorted((pos for pos, (level, _date) in cells.items() if level > 0), key=lambda pos: cells[pos][1])
    entry_row = 3 if (3, 0) in grid else min(grid)[0]

    # One square, parked outside the left edge of the calendar.
    body = [(entry_row, -APPROACH)]
    eaten: set[tuple[int, int]] = set()
    frames: list[Frame] = []

    def snap(repeat: int = 1) -> None:
        frames.extend([(body.copy(), frozenset(eaten))] * repeat)

    snap(4)
    for col in range(-APPROACH + 1, 1):
        body = [(entry_row, col)]
        snap()

    remaining = foods.copy()
    while remaining:
        goal = remaining.pop(0)
        while body[0] != goal:
            step = next_step(grid, body[0], goal, body)
            body.insert(0, step)
            if step == goal:
                eaten.add(step)
            else:
                body.pop()
            snap()

    snap(HOLD)
    return frames


def _keyframes(name: str, samples: list[str], total: float) -> str:
    """Linear keyframes: one point at every change, plus the point right before it."""
    count = len(samples)
    keep = {0, count - 1}
    for index in range(1, count):
        if samples[index] != samples[index - 1]:
            keep.update((index - 1, index))
    points = [(index / (count - 1) * total, samples[index]) for index in sorted(keep)]
    return f"@keyframes {name}{{" + "".join(f"{t:.3f}%{{{style}}}" for t, style in points) + "}"


def render(
    cells: dict[tuple[int, int], tuple[int, str]],
    frames: list[Frame],
    levels: tuple[str, ...],
    border: str,
    snake: str,
    halo: str,
) -> str:
    rows = max(row for row, _col in cells) + 1
    cols = max(col for _row, col in cells) + 1
    width = (cols - 1) * STEP + CELL
    height = (rows - 1) * STEP + CELL
    play_ms = (len(frames) - 1) * STEP_MS
    duration = play_ms + RESET_MS
    play_pct = play_ms / duration * 100
    empty = levels[0]
    foods = {pos for pos, (level, _date) in cells.items() if level > 0}
    length = max(len(body) for body, _eaten in frames)

    styles = [
        f".d{{stroke:{border};stroke-width:1px}}",
        f".e,.s,.g{{animation-duration:{duration}ms;animation-iteration-count:infinite;animation-timing-function:linear}}",
        f".s{{fill:{snake};stroke:{halo};stroke-width:1.5px}}",
        # The snake fades out while the calendar refills, then the film starts again from the left.
        f"@keyframes g{{0%{{opacity:1}}{play_pct:.3f}%{{opacity:1}}100%{{opacity:0}}}}",
    ]
    shapes: list[str] = []

    for index, (pos, (level, _date)) in enumerate(sorted(cells.items(), key=lambda item: (item[0][1], item[0][0]))):
        row, col = pos
        attrs = f'x="{col * STEP}" y="{row * STEP}" width="{CELL}" height="{CELL}" rx="{RADIUS}"'
        if pos not in foods:
            shapes.append(f'<rect class="d" {attrs} fill="{levels[level]}"/>')
            continue
        samples = [f"fill:{empty}" if pos in eaten else f"fill:{levels[level]}" for _body, eaten in frames]
        rule = _keyframes(f"e{index}", samples, play_pct)
        rule = rule[:-1] + f"100%{{fill:{levels[level]}}}}}"
        styles.append(rule)
        shapes.append(f'<rect class="d e" {attrs} fill="{levels[level]}" style="animation-name:e{index}"/>')

    segments: list[str] = []
    # Tail first, so the head is drawn on top.
    for segment in reversed(range(length)):
        samples = []
        for body, _eaten in frames:
            # Segments the snake has not grown yet wait under its tail, so new ones come out of it.
            row, col = body[min(segment, len(body) - 1)]
            samples.append(f"transform:translate({col * STEP}px,{row * STEP}px)")
        rule = _keyframes(f"s{segment}", samples, play_pct)
        styles.append(rule[:-1] + f"100%{{{samples[-1]}}}}}")
        radius = HEAD_RADIUS if segment == 0 else BODY_RADIUS
        segments.append(
            f'<rect class="s" width="{CELL}" height="{CELL}" rx="{radius}" style="animation-name:s{segment}"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'aria-label="A green snake eating through the GitHub contribution calendar">'
        f"<style>{''.join(styles)}</style>{''.join(shapes)}"
        f'<g class="g" style="animation-name:g">{"".join(segments)}</g></svg>'
    )


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "assets")
    username = sys.argv[2] if len(sys.argv) > 2 else "mbcfranco"
    cells = fetch_calendar(username)
    frames = play(cells)
    foods = sum(level > 0 for level, _date in cells.values())
    if len(frames[-1][1]) != foods:
        raise SystemExit("The snake finished without eating every contribution day.")
    out.mkdir(parents=True, exist_ok=True)
    themes = (
        ("snake-light.svg", LIGHT_LEVELS, LIGHT_BORDER, SNAKE_LIGHT, HALO_LIGHT),
        ("snake-dark.svg", DARK_LEVELS, DARK_BORDER, SNAKE_DARK, HALO_DARK),
    )
    for name, levels, border, snake, halo in themes:
        (out / name).write_text(render(cells, frames, levels, border, snake, halo))
    grown = max(len(body) for body, _eaten in frames)
    print(f"{len(cells)} days, {foods} eaten, snake grows to {grown}, {len(frames)} frames")


if __name__ == "__main__":
    main()
