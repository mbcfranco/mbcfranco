#!/usr/bin/env python3
"""Draw a GitHub contribution calendar with a green snake that grows when it eats a day.

The squares, gaps and colours match the public contribution graph. There is no
progress bar under the grid. The snake starts as one square and gains one square
for every contribution day it eats.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from collections import deque
from pathlib import Path

USER_AGENT = "Mozilla/5.0 (compatible; contribution-snake/1.0)"
CELL = 11
GAP = 4
STEP = CELL + GAP
RADIUS = 2

# Colours from GitHub's current contribution graph (light and dark stylesheets).
LIGHT_LEVELS = ("#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329")
DARK_LEVELS = ("#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364")
LIGHT_BORDER = "#1f23280d"
DARK_BORDER = "#0104090d"
SNAKE_LIGHT = "#2da44e"
SNAKE_DARK = "#3fb950"
HALO_LIGHT = "#ffffff"
HALO_DARK = "#0d1117"


def fetch_calendar(username: str) -> dict[tuple[int, int], int]:
    request = urllib.request.Request(
        f"https://github.com/users/{username}/contributions",
        headers={"User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", "replace")

    cells: dict[tuple[int, int], int] = {}
    for tag in re.findall(r"<td\b[^>]*>", html):
        match = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', tag)
        level = re.search(r'data-level="(\d)"', tag)
        if not match or not level:
            continue
        cells[(int(match.group(1)), int(match.group(2)))] = int(level.group(1))
    if not cells:
        raise SystemExit("GitHub returned a contribution graph with no days.")
    return cells


def shortest_path(
    grid: set[tuple[int, int]],
    start: tuple[int, int],
    goal: tuple[int, int],
) -> list[tuple[int, int]]:
    if start == goal:
        return [start]
    queue: deque[tuple[int, int]] = deque([start])
    previous: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    while queue:
        row, col = queue.popleft()
        for nxt in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
            if nxt not in grid or nxt in previous:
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
    raise SystemExit(f"No path from {start} to {goal}.")


def build_route(cells: dict[tuple[int, int], int]) -> list[tuple[int, int]]:
    """Walk to each contribution day in calendar order, then a few squares past the last one."""
    grid = set(cells)
    foods = sorted((pos for pos, level in cells.items() if level > 0), key=lambda pos: (pos[1], pos[0]))
    if not foods:
        origin = min(grid, key=lambda pos: (pos[1], pos[0]))
        return [origin]

    start = foods[0]
    for _ in range(5):
        left = (start[0], start[1] - 1)
        if left not in grid:
            break
        start = left

    route = [start]
    for food in foods:
        route.extend(shortest_path(grid, route[-1], food)[1:])

    direction = (0, 1)
    if len(route) >= 2:
        direction = (route[-1][0] - route[-2][0], route[-1][1] - route[-2][1])
    cursor = route[-1]
    options = (direction, (0, 1), (1, 0), (0, -1), (-1, 0))
    for _ in range(6):
        for drow, dcol in options:
            nxt = (cursor[0] + drow, cursor[1] + dcol)
            if nxt in grid and nxt not in route[-6:]:
                route.append(nxt)
                cursor = nxt
                break
        else:
            break
    return route


def simulate(route: list[tuple[int, int]], foods: set[tuple[int, int]]):
    """Return one snapshot per step. The body grows only on a new contribution day."""
    body = [route[0]]
    eaten: set[tuple[int, int]] = set()
    if route[0] in foods:
        eaten.add(route[0])
    frames = [(body.copy(), eaten.copy())]
    for cell in route[1:]:
        body.insert(0, cell)
        if cell in foods and cell not in eaten:
            eaten.add(cell)
        else:
            body.pop()
        frames.append((body.copy(), eaten.copy()))
    frames.extend([frames[-1]] * 14)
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
    frames = []
    for time, style in _points(samples):
        frames.append(f"{time * 100:.4f}%{{{style}}}")
    return f"@keyframes {name}{{{''.join(frames)}}}"


def render(
    cells: dict[tuple[int, int], int],
    frames: list[tuple[list[tuple[int, int]], set[tuple[int, int]]]],
    levels: tuple[str, ...],
    border: str,
    snake: str,
    halo: str,
) -> str:
    rows = max(row for row, _col in cells) + 1
    cols = max(col for _row, col in cells) + 1
    width = (cols - 1) * STEP + CELL
    height = (rows - 1) * STEP + CELL
    duration = max(len(frames) * (130 if len(frames) < 50 else 70 if len(frames) < 160 else 42), 1)
    foods = {pos for pos, level in cells.items() if level > 0}
    empty = levels[0]
    max_length = max(len(body) for body, _eaten in frames)

    styles = [
        ".day{shape-rendering:geometricPrecision}",
        f".snake{{shape-rendering:geometricPrecision;fill:{snake};stroke:{halo};stroke-width:1.25;"
        f"animation-duration:{duration}ms;animation-timing-function:step-end;animation-iteration-count:infinite}}",
        f".eaten{{animation-duration:{duration}ms;animation-timing-function:step-end;animation-iteration-count:infinite}}",
    ]
    shapes: list[str] = []

    for index, (pos, level) in enumerate(sorted(cells.items(), key=lambda item: (item[0][1], item[0][0]))):
        row, col = pos
        x = col * STEP
        y = row * STEP
        color = levels[level]
        if pos not in foods:
            shapes.append(
                f'<rect class="day" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="{RADIUS}" '
                f'fill="{color}" stroke="{border}" stroke-width="1"/>'
            )
            continue
        samples = []
        for _body, eaten in frames:
            samples.append(f"fill:{empty}" if pos in eaten else f"fill:{color}")
        name = f"e{index}"
        styles.append(_rule(name, samples))
        shapes.append(
            f'<rect class="day eaten" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="{RADIUS}" '
            f'fill="{color}" stroke="{border}" stroke-width="1" style="animation-name:{name}"/>'
        )

    for segment in range(max_length):
        samples = []
        for body, _eaten in frames:
            if segment >= len(body):
                samples.append("opacity:0;transform:translate(-24px,-24px)")
                continue
            row, col = body[segment]
            samples.append(f"opacity:1;transform:translate({col * STEP}px,{row * STEP}px)")
        name = f"s{segment}"
        styles.append(_rule(name, samples))
        radius = 3 if segment == 0 else RADIUS
        shapes.append(
            f'<rect class="snake" width="{CELL}" height="{CELL}" rx="{radius}" '
            f'style="animation-name:{name}"/>'
        )

    style = "".join(styles)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 {width + 2} {height + 2}" '
        f'width="{width}" height="{height}" role="img" '
        f'aria-label="Green snake eating through the GitHub contribution calendar">'
        f"<style>{style}</style>"
        f"{''.join(shapes)}</svg>"
    )


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    username = sys.argv[2] if len(sys.argv) > 2 else "mbcfranco"
    cells = fetch_calendar(username)
    foods = {pos for pos, level in cells.items() if level > 0}
    frames = simulate(build_route(cells), foods)
    out.mkdir(parents=True, exist_ok=True)
    (out / "github-contribution-grid-snake.svg").write_text(
        render(cells, frames, LIGHT_LEVELS, LIGHT_BORDER, SNAKE_LIGHT, HALO_LIGHT)
    )
    (out / "github-contribution-grid-snake-dark.svg").write_text(
        render(cells, frames, DARK_LEVELS, DARK_BORDER, SNAKE_DARK, HALO_DARK)
    )
    grown = max(len(body) for body, _eaten in frames)
    print(f"{len(cells)} days, {len(foods)} with contributions, snake grows to {grown}")


if __name__ == "__main__":
    main()
