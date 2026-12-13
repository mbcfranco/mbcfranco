#!/usr/bin/env python3
"""Animate a green snake across Marcelo Franco's GitHub contribution calendar.

Food is spread across the calendar. The snake starts off the left edge and grows one square
per pellet. The GitHub contribution cells keep their original colours. Plain SVG with CSS
keyframes plays inside a GitHub profile README.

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
from random import Random

CELL = 11
GAP = 4
STEP = CELL + GAP
RADIUS = 2
HEAD_RADIUS = 4
BODY_RADIUS = 3.5
APPROACH = 3  # squares outside the left edge where the snake starts
STEP_MS = 85  # one square of movement
HOLD = 10  # frames to hold at the end of the round
RESET_MS = 900  # fade the snake out before looping
FOOD_SECTION_WIDTH = 6  # one pellet per group of weeks

LIGHT_LEVELS = ("#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329")
DARK_LEVELS = ("#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364")
LIGHT_BORDER = "#1f23280d"
DARK_BORDER = "#0104090d"
SNAKE_LIGHT = "#2da44e"
SNAKE_DARK = "#3fb950"
FOOD_LIGHT = "#bc4c00"
FOOD_DARK = "#f0883e"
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

# body (head first), remaining food
Position = tuple[int, int]
Frame = tuple[list[Position], frozenset[Position]]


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
    grid: set[Position],
    start: Position,
    goals: set[Position],
    blocked: set[Position],
) -> list[Position] | None:
    """Find a shortest route to any goal, excluding the starting square."""
    queue = deque([start])
    previous: dict[Position, Position] = {start: start}
    while queue:
        row, col = queue.popleft()
        for nxt in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
            if nxt not in grid or nxt in previous or nxt in blocked:
                continue
            previous[nxt] = (row, col)
            if nxt in goals:
                path = [nxt]
                while previous[path[-1]] != start:
                    path.append(previous[path[-1]])
                return path[::-1]
            queue.append(nxt)
    return None


def place_food(grid: set[Position], entry: Position) -> set[Position]:
    # Keep the generated animation reproducible and leave space between neighbouring sections.
    random = Random(0)
    available = sorted(grid - {entry})
    foods: set[Position] = set()
    for start in range(entry[1], max(col for _row, col in grid) + 1, FOOD_SECTION_WIDTH):
        end = start + FOOD_SECTION_WIDTH
        section = [pos for pos in available if start <= pos[1] < end]
        interior = [pos for pos in section if start < pos[1] < end - 1]
        if section:
            foods.add(random.choice(interior or section))
    return foods


def play(cells: dict[Position, tuple[int, str]]) -> list[Frame]:
    grid = set(cells)
    entry_col = min(col for _row, col in grid)
    entry = min((pos for pos in grid if pos[1] == entry_col), key=lambda pos: (abs(pos[0] - 3), pos[0]))
    entry_row, entry_col = entry
    remaining = place_food(grid, entry)

    # One square, parked outside the left edge of the calendar.
    body = [(entry_row, entry_col - APPROACH)]
    frames: list[Frame] = []

    def snap(repeat: int = 1) -> None:
        frames.extend([(body.copy(), frozenset(remaining))] * repeat)

    snap(4)
    for col in range(entry_col - APPROACH + 1, entry_col + 1):
        body = [(entry_row, col)]
        snap()

    seen: set[tuple[Position, ...]] = set()
    while remaining:
        state = tuple(body)
        if state in seen:
            break
        seen.add(state)

        # A pellet is always on a free square. The tail vacates its square on moves without food.
        blocked = set(body[1:-1])
        path = bfs(grid, body[0], remaining, blocked)
        if path is None:
            # Move towards the tail, then look for food again as the body shifts.
            detour = bfs(grid, body[0], {body[-1]}, blocked)
            if detour is None:
                detour = bfs(grid, body[0], grid - blocked, blocked)
            if detour is None:
                break
            path = detour[:1]

        for step in path:
            body.insert(0, step)
            if step in remaining:
                remaining.remove(step)
            else:
                body.pop()
            snap()

    snap(HOLD)
    return frames


def _keyframes(name: str, samples: list[str], total: float) -> str:
    """Write a keyframe on each change and on the frame immediately before it."""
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
    food: str,
    halo: str,
) -> str:
    rows = max(row for row, _col in cells) + 1
    cols = max(col for _row, col in cells) + 1
    width = (cols - 1) * STEP + CELL
    height = (rows - 1) * STEP + CELL
    play_ms = (len(frames) - 1) * STEP_MS
    duration = play_ms + RESET_MS
    play_pct = play_ms / duration * 100
    length = max(len(body) for body, _remaining in frames)

    styles = [
        f".d{{stroke:{border};stroke-width:1px}}",
        f".f,.s,.g{{animation-duration:{duration}ms;animation-iteration-count:infinite}}",
        ".f,.s{animation-timing-function:step-end}",
        ".g{animation-timing-function:linear}",
        f".f{{fill:{food};stroke:{halo};stroke-width:1px}}",
        f".s{{fill:{snake};stroke:{halo};stroke-width:1.5px}}",
        f"@keyframes g{{0%{{opacity:1}}{play_pct:.3f}%{{opacity:1}}100%{{opacity:0}}}}",
    ]
    shapes: list[str] = []

    for (row, col), (level, _date) in sorted(cells.items(), key=lambda item: (item[0][1], item[0][0])):
        attrs = f'x="{col * STEP}" y="{row * STEP}" width="{CELL}" height="{CELL}" rx="{RADIUS}"'
        shapes.append(f'<rect class="d" {attrs} fill="{levels[level]}"/>')

    for index, pos in enumerate(sorted(frames[0][1])):
        row, col = pos
        samples = ["opacity:1" if pos in remaining else "opacity:0" for _body, remaining in frames]
        rule = _keyframes(f"f{index}", samples, play_pct)
        styles.append(rule[:-1] + f"100%{{{samples[-1]}}}}}")
        x = col * STEP + CELL / 2
        y = row * STEP + CELL / 2
        shapes.append(f'<circle class="f" cx="{x}" cy="{y}" r="3.5" style="animation-name:f{index}"/>')

    segments: list[str] = []
    # Tail first, so the head is drawn on top.
    for segment in reversed(range(length)):
        samples = []
        for body, _remaining in frames:
            if segment >= len(body):
                samples.append("opacity:0")
                continue
            row, col = body[segment]
            samples.append(f"opacity:1;transform:translate({col * STEP}px,{row * STEP}px)")
        rule = _keyframes(f"s{segment}", samples, play_pct)
        styles.append(rule[:-1] + f"100%{{{samples[-1]}}}}}")
        radius = HEAD_RADIUS if segment == 0 else BODY_RADIUS
        segments.append(
            f'<rect class="s" width="{CELL}" height="{CELL}" rx="{radius}" style="animation-name:s{segment}"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'aria-label="A green snake eating orange pellets across the GitHub contribution calendar">'
        f"<style>{''.join(styles)}</style>{''.join(shapes)}"
        f'<g class="g" style="animation-name:g">{"".join(segments)}</g></svg>'
    )


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "assets")
    username = sys.argv[2] if len(sys.argv) > 2 else "mbcfranco"
    cells = fetch_calendar(username)
    frames = play(cells)
    out.mkdir(parents=True, exist_ok=True)
    themes = (
        ("snake-light.svg", LIGHT_LEVELS, LIGHT_BORDER, SNAKE_LIGHT, FOOD_LIGHT, HALO_LIGHT),
        ("snake-dark.svg", DARK_LEVELS, DARK_BORDER, SNAKE_DARK, FOOD_DARK, HALO_DARK),
    )
    for name, levels, border, snake, food, halo in themes:
        (out / name).write_text(render(cells, frames, levels, border, snake, food, halo), encoding="utf-8")
    foods = len(frames[0][1])
    eaten = foods - len(frames[-1][1])
    print(f"{len(cells)} days, {eaten}/{foods} pellets eaten, {len(frames)} frames")


if __name__ == "__main__":
    main()
