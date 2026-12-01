#!/usr/bin/env python3
"""Animate a green snake across Marcelo Franco's GitHub contribution calendar.

The snake starts off the left edge, grows once for every contribution day it
eats, and only then does a house appear. She goes inside. The house and the
snake leave, and WELCOME TO MY PROFILE fades in at the center.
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
APPROACH = 12

LIGHT_LEVELS = ("#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329")
DARK_LEVELS = ("#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364")
LIGHT_BORDER = "#1f23280d"
DARK_BORDER = "#0104090d"
SNAKE_LIGHT = "#2da44e"
SNAKE_DARK = "#3fb950"
HALO_LIGHT = "#ffffff"
HALO_DARK = "#0d1117"
TEXT_LIGHT = "#1f2328"
TEXT_DARK = "#f0f6fc"
HOUSE_LIGHT = ("#2da44e", "#116329", "#ffffff")
HOUSE_DARK = ("#3fb950", "#196c2e", "#0d1117")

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

# body, eaten, house visible, snake visible, text visible
Frame = tuple[list[tuple[int, int]], frozenset[tuple[int, int]], int, int, int]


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
    gate = max((pos for pos in grid if pos[0] == entry_row), key=lambda pos: pos[1], default=max(grid, key=lambda pos: pos[1]))
    door = (gate[0], gate[1] + 2)

    body = [(entry_row, -APPROACH)]
    eaten: set[tuple[int, int]] = set()
    frames: list[Frame] = []

    def snap(house: int, snake: int, text: int, repeat: int = 1) -> None:
        frames.extend([(body.copy(), frozenset(eaten), house, snake, text)] * repeat)

    snap(0, 1, 0, 5)
    for col in range(-APPROACH + 1, 0):
        body = [(entry_row, col)]
        snap(0, 1, 0)

    head = (entry_row, 0) if (entry_row, 0) in grid else min(grid, key=lambda pos: (pos[1], pos[0]))
    body = [head]
    snap(0, 1, 0)

    remaining = foods.copy()
    while remaining:
        goal = remaining[0]
        while body[0] != goal:
            step = next_step(grid, body[0], goal, body)
            body.insert(0, step)
            if step == goal:
                eaten.add(step)
            else:
                body.pop()
            house = 1 if len(eaten) == len(foods) else 0
            snap(house, 1, 0)
        remaining.pop(0)

    while body[0] != gate:
        step = next_step(grid, body[0], gate, body)
        body.insert(0, step)
        body.pop()
        snap(1, 1, 0)
    while body[0] != door:
        row, col = body[0]
        body.insert(0, (row, col + 1) if row == door[0] else (row + (1 if door[0] > row else -1), col))
        body.pop()
        snap(1, 1, 0)

    snap(1, 0, 0, 6)
    snap(0, 0, 0, 4)
    snap(0, 0, 1, 28)
    snap(0, 0, 0, 5)
    return frames


def _points(samples: list[str]) -> list[tuple[float, str]]:
    total = len(samples)
    points = [(0.0, samples[0])]
    for index in range(1, total):
        if samples[index] != samples[index - 1]:
            points.append((index / total, samples[index]))
    points.append((1.0, samples[-1]))
    return points


def _rule(name: str, samples: list[str]) -> str:
    frames = "".join(f"{time * 100:.4f}%{{{style}}}" for time, style in _points(samples))
    return f"@keyframes {name}{{{frames}}}"


def render(
    cells: dict[tuple[int, int], tuple[int, str]],
    frames: list[Frame],
    levels: tuple[str, ...],
    border: str,
    snake: str,
    halo: str,
    text_color: str,
    house_colors: tuple[str, str, str],
) -> str:
    rows = max(row for row, _col in cells) + 1
    cols = max(col for _row, col in cells) + 1
    origin = APPROACH * STEP
    width = origin + (cols - 1) * STEP + CELL + 3 * STEP
    height = (rows - 1) * STEP + CELL
    duration = len(frames) * (70 if len(frames) < 220 else 48)
    empty = levels[0]
    foods = {pos for pos, (level, _date) in cells.items() if level > 0}
    max_length = max(len(body) for body, *_rest in frames)
    styles = [
        ".day{shape-rendering:geometricPrecision}",
        f".snake{{shape-rendering:geometricPrecision;fill:{snake};stroke:{halo};stroke-width:1.25;"
        f"animation:{duration}ms step-end infinite}}",
        f".eaten{{animation:{duration}ms step-end infinite}}",
        f".house,.welcome{{animation:{duration}ms ease infinite}}",
        f".welcome{{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;"
        f"font-size:26px;font-weight:700;letter-spacing:1.4px;fill:{text_color}}}",
    ]
    shapes: list[str] = []

    for index, (pos, (level, _date)) in enumerate(sorted(cells.items(), key=lambda item: (item[0][1], item[0][0]))):
        row, col = pos
        x = origin + col * STEP
        y = row * STEP
        color = levels[level]
        if pos not in foods:
            shapes.append(
                f'<rect class="day" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="{RADIUS}" '
                f'fill="{color}" stroke="{border}" stroke-width="1"/>'
            )
            continue
        samples = [f"fill:{empty}" if pos in eaten else f"fill:{color}" for _body, eaten, *_flags in frames]
        styles.append(_rule(f"e{index}", samples))
        shapes.append(
            f'<rect class="day eaten" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="{RADIUS}" fill="{color}" '
            f'stroke="{border}" stroke-width="1" style="animation-name:e{index}"/>'
        )

    for segment in range(max_length):
        samples = []
        for body, _eaten, _house, snake_on, _text in frames:
            if not snake_on or segment >= len(body):
                samples.append("opacity:0;transform:translate(-40px,-40px)")
                continue
            row, col = body[segment]
            samples.append(f"opacity:1;transform:translate({origin + col * STEP}px,{row * STEP}px)")
        styles.append(_rule(f"s{segment}", samples))
        radius = 3 if segment == 0 else RADIUS
        shapes.append(
            f'<rect class="snake" width="{CELL}" height="{CELL}" rx="{radius}" style="animation-name:s{segment}"/>'
        )

    wall, roof, door_color = house_colors
    door = frames[-1][0][0]
    # The door coordinate is the last place the head stood while the snake was visible.
    for body, _eaten, house, snake_on, _text in frames:
        if house and snake_on:
            door = body[0]
    hx = origin + door[1] * STEP
    hy = door[0] * STEP - 8
    samples = [f"opacity:{house}" for _body, _eaten, house, _snake, _text in frames]
    styles.append(_rule("hut", samples))
    shapes.append(
        f'<g class="house" style="animation-name:hut">'
        f'<polygon points="{hx - 3},{hy + 10} {hx + CELL / 2},{hy - 1} {hx + CELL + 3},{hy + 10}" fill="{roof}"/>'
        f'<rect x="{hx}" y="{hy + 10}" width="{CELL}" height="{CELL + 4}" rx="1" fill="{wall}"/>'
        f'<rect x="{hx + 3.5}" y="{hy + 15}" width="4" height="8" rx="0.5" fill="{door_color}"/>'
        f"</g>"
    )

    samples = [f"opacity:{text}" for *_head, text in frames]
    styles.append(_rule("title", samples))
    cx = origin + ((cols - 1) * STEP + CELL) / 2
    cy = height / 2
    shapes.append(
        f'<text class="welcome" x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="central" '
        f'style="animation-name:title">WELCOME TO MY PROFILE</text>'
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -6 {width + 8} {height + 12}" '
        f'width="{width:.0f}" height="{height}" role="img" '
        f'aria-label="A green snake eats the contribution calendar, goes into a house, '
        f'then WELCOME TO MY PROFILE appears">'
        f"<style>{''.join(styles)}</style>{''.join(shapes)}</svg>"
    )


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "assets")
    username = sys.argv[2] if len(sys.argv) > 2 else "mbcfranco"
    cells = fetch_calendar(username)
    frames = play(cells)
    foods = sum(level > 0 for level, _date in cells.values())
    house_at = next(index for index, frame in enumerate(frames) if frame[2])
    text_at = next(index for index, frame in enumerate(frames) if frame[4])
    eaten_when_house = frames[house_at][1]
    if len(eaten_when_house) != foods:
        raise SystemExit("The house appeared before every contribution day was eaten.")
    if any(frame[2] for frame in frames[text_at:]):
        raise SystemExit("The house is still visible after the welcome text.")
    out.mkdir(parents=True, exist_ok=True)
    themes = (
        ("github-contribution-grid-snake.svg", LIGHT_LEVELS, LIGHT_BORDER, SNAKE_LIGHT, HALO_LIGHT, TEXT_LIGHT, HOUSE_LIGHT),
        ("github-contribution-grid-snake-dark.svg", DARK_LEVELS, DARK_BORDER, SNAKE_DARK, HALO_DARK, TEXT_DARK, HOUSE_DARK),
    )
    for name, levels, border, snake, halo, text, house in themes:
        (out / name).write_text(render(cells, frames, levels, border, snake, halo, text, house))
    grown = max(len(body) for body, *_rest in frames)
    print(
        f"{len(cells)} days, {foods} eaten, snake grows to {grown}, "
        f"house at frame {house_at}, welcome at frame {text_at}, {len(frames)} frames"
    )


if __name__ == "__main__":
    main()
