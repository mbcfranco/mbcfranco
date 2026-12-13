#!/usr/bin/env python3
"""Generate the animated contribution-calendar runner for the profile README.

    python3 scripts/contribution_dino.py assets mbcfranco
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from contribution_snake import (
    CELL,
    DARK_BORDER,
    DARK_LEVELS,
    LIGHT_BORDER,
    LIGHT_LEVELS,
    RADIUS,
    STEP,
    fetch_calendar,
)

CALENDAR_MS = 1_000
FORM_MS = 1_200
PLAY_START = CALENDAR_MS + FORM_MS
PLAY_MS = 10_000
CRASH_MS = PLAY_START + PLAY_MS
RESULT_MS = CRASH_MS + 190
LOOP_MS = CRASH_MS + 1_800
RESET_FADE_MS = 260

HEIGHT = 142
MIN_WIDTH = 761
GROUND = 120
DINO_X = 142
DINO_PIXEL = 4
SPEED = 0.28  # obstacle pixels per millisecond
CONTACT_X = DINO_X + 76
CRASH_CONTACT_X = DINO_X + 59.9  # the nearest cactus arm touches the torso on the crash frame

# Drawn on the same pixel grid so the transformation lands on the first running pose.
UPRIGHT = (
    "............ll",
    "...........lggl",
    "..........lgggggg",
    "..........gglegggg",
    "..........gggeggglll",
    "..........gggggggggg",
    ".........dgggllllll",
    "..l.....dgggll",
    ".lgg...dgggggggl",
    "..gggggggggggldl",
    "...dgggggggld",
    "....dddgggld",
    ".......dddd",
)
LOW = (
    "..............ll",
    ".............lggl",
    "............lgggggg",
    ".l...lgggggggglegggg",
    "..gggggggggggggegggll",
    "...dggggggggggggggggg",
    ".....ddgggggglllllll",
    ".......dddddd...",
)
POSES = {
    "stride-a": UPRIGHT + (".......d..g", ".......dg.gg", ".......dgg"),
    "stride-b": UPRIGHT + ("......dd.g", ".....dd..g", ".........ggg"),
    "jump": UPRIGHT + ("......dg.dg", ".......d..gg", "..........gg"),
    "duck": LOW + (".......d.g..dg", ".......dgg...gg"),
    "hit": UPRIGHT[:3] + ("..........ggegeggg", "..........gggeggglll", "..........ggegegggg") + UPRIGHT[6:]
    + (".......d..g", ".......dg.gg", ".......dgg"),
}
CACTUS = (
    "....lg",
    "....gg",
    ".lg.gg",
    ".gg.gg..l",
    ".gg.gg.gg",
    ".gg.gg.gg",
    "..gggggg",
    "....gg",
    "....dg",
)
BIRD_UP = (".....lg", "....lgg", "..gggg..d", "lgggggggg", "..ddg", "")
BIRD_DOWN = ("", "", "..gggg..d", "lgggggggg", "..dddgg", ".....dg")


@dataclass(frozen=True)
class Obstacle:
    contact_ms: int  # relative to the start of the run
    kind: str
    response: str


OBSTACLES = (
    Obstacle(1_850, "cactus", "jump"),
    Obstacle(3_550, "cactus-pair", "jump"),
    Obstacle(5_350, "bird", "duck"),
    Obstacle(6_900, "cactus", "jump"),
    Obstacle(8_350, "bird", "duck"),
    Obstacle(PLAY_MS, "cactus-pair", "hit"),
)
JUMP_BEFORE = 220
JUMP_AFTER = 560
JUMP_HEIGHT = 53
DUCK_BEFORE = 130
DUCK_AFTER = 420


@dataclass(frozen=True)
class Theme:
    levels: tuple[str, ...]
    border: str
    dinosaur: dict[str, str]
    plants: dict[str, str]
    bird: dict[str, str]
    track: str
    text: str
    result_surface: str
    result_border: str


THEMES = {
    "light": Theme(
        LIGHT_LEVELS, LIGHT_BORDER,
        {"g": "#21834f", "l": "#80d99c", "d": "#155738", "e": "#082b20"},
        {"g": "#507953", "l": "#81a96a", "d": "#315840"},
        {"g": "#505f63", "l": "#899a9a", "d": "#354649"},
        "#768682", "#184833", "#eff8f1", "#98bba2",
    ),
    "dark": Theme(
        DARK_LEVELS, DARK_BORDER,
        {"g": "#48bd73", "l": "#a7edb5", "d": "#26784b", "e": "#0b3728"},
        {"g": "#699b62", "l": "#a1cc79", "d": "#406d46"},
        {"g": "#9ba9ad", "l": "#c0ccca", "d": "#687e80"},
        "#718582", "#abebbe", "#15251d", "#50745c",
    ),
}

Position = tuple[int, int]
Calendar = dict[Position, tuple[int, str]]
PixelRun = tuple[int, int, int, str]


def pixel_runs(rows: tuple[str, ...], pixel: int) -> list[PixelRun]:
    runs = []
    for row, line in enumerate(rows):
        x = 0
        for colour, group in groupby(line):
            width = len(list(group)) * pixel
            if colour != ".":
                runs.append((x, (row - len(rows)) * pixel, width, colour))
            x += width
    return runs


def pixel_art(rows: tuple[str, ...], pixel: int, palette: dict[str, str]) -> str:
    return "".join(
        f'<rect x="{x}" y="{y}" width="{width}" height="{pixel}" fill="{palette[colour]}"/>'
        for x, y, width, colour in pixel_runs(rows, pixel)
    )


def keyframes(name: str, stops: list[tuple[int, str]]) -> str:
    frames = "".join(f"{time / LOOP_MS * 100:.5f}%{{{value}}}" for time, value in stops)
    return f"@keyframes {name}{{{frames}}}"


def pose_at(time: int) -> str:
    if time >= PLAY_MS:
        return "hit"
    for obstacle in OBSTACLES:
        elapsed = time - obstacle.contact_ms
        if obstacle.response == "jump" and -JUMP_BEFORE <= elapsed < JUMP_AFTER:
            return "jump"
        if obstacle.response == "duck" and -DUCK_BEFORE <= elapsed < DUCK_AFTER:
            return "duck"
    return "stride-a" if time // 120 % 2 == 0 else "stride-b"


def jump_height(time: int) -> float:
    for obstacle in OBSTACLES:
        elapsed = time - obstacle.contact_ms
        if obstacle.response == "jump" and -JUMP_BEFORE < elapsed < JUMP_AFTER:
            progress = (elapsed + JUMP_BEFORE) / (JUMP_BEFORE + JUMP_AFTER)
            return 4 * JUMP_HEIGHT * progress * (1 - progress)
    return 0


def obstacle_x(obstacle: Obstacle, time: int) -> float:
    contact = CRASH_CONTACT_X if obstacle.response == "hit" else CONTACT_X
    return contact + (obstacle.contact_ms - time) * SPEED


def motion_styles() -> list[str]:
    settle = PLAY_START - 120
    result_visible = RESULT_MS + 170
    reset_start = LOOP_MS - RESET_FADE_MS
    fade_in = "opacity:0;animation-timing-function:ease-in-out"
    fade_out = "opacity:1;animation-timing-function:ease-in-out"
    calendar_scale = CELL / DINO_PIXEL
    origin = (
        f"transform:translate(var(--sx),var(--sy)) scale({calendar_scale});fill:var(--from);"
        f"rx:{RADIUS / calendar_scale:.6f}px;stroke-width:{1 / calendar_scale:.6f}px;stroke-opacity:1"
    )
    assembled = (
        "transform:translate(var(--tx),var(--ty)) scale(1);fill:var(--to);rx:0px;stroke-opacity:0"
    )
    styles = [
        ".animated{animation-duration:var(--loop);animation-iteration-count:infinite;animation-timing-function:linear}",
        ".particles,.pose{animation-timing-function:step-end}",
        ".scene,.particles,.result{opacity:0}",
        ".inactive{animation-name:inactive}.active{animation-name:active}",
        ".scene{animation-name:scene}.particles{animation-name:particles,pixel-edges}",
        ".particle{animation-name:form}.particle-copy{animation-name:form,split}",
        ".lift{animation-name:lift}.gravel{animation-name:gravel}.world{animation-name:world}",
        ".result{animation-name:result}.restart-progress{animation-name:restart-progress;transform-origin:0 0}",
        ".pose{visibility:hidden}.stride-a{visibility:visible}",
        ".pixel{shape-rendering:crispEdges}",
        ".wing-up,.wing-down{animation:340ms step-end infinite wings}",
        ".wing-down{animation-delay:-170ms}",
        "@keyframes wings{0%{visibility:visible}50%{visibility:hidden}}",
        "@media(prefers-reduced-motion:reduce){"
        ".animated,.wing-up,.wing-down{animation:none!important}.scene,.particles{display:none}}",
        # Fade the calendar in as the end screen fades out, so the loop joins two identical frames.
        keyframes("inactive", [(0, "opacity:1"), (CALENDAR_MS, "opacity:1"),
                               (settle, "opacity:0"), (reset_start, fade_in), (LOOP_MS, "opacity:1")]),
        keyframes("active", [(0, "opacity:1;animation-timing-function:step-end"), (CALENDAR_MS, "opacity:0"),
                             (reset_start, fade_in), (LOOP_MS, "opacity:1")]),
        keyframes("scene", [(0, "opacity:0"), (settle, "opacity:0"), (PLAY_START, "opacity:1"),
                            (reset_start, fade_out), (LOOP_MS, "opacity:0")]),
        # Hand off to the runner once the fully assembled pixels and its first pose align.
        keyframes("particles", [(0, "opacity:0"), (CALENDAR_MS, "opacity:1"),
                                (PLAY_START, "opacity:0"), (LOOP_MS, "opacity:0")]),
        keyframes("pixel-edges", [(0, "shape-rendering:auto"), (settle, "shape-rendering:crispEdges"),
                                  (LOOP_MS, "shape-rendering:crispEdges")]),
        keyframes("split", [(0, "opacity:0"), (CALENDAR_MS + 80, "opacity:0"),
                            (CALENDAR_MS + 450, "opacity:1"), (LOOP_MS, "opacity:1")]),
        keyframes("form", [
            (0, origin),
            (CALENDAR_MS, f"{origin};animation-timing-function:cubic-bezier(.36,0,.28,1)"),
            (settle, assembled),
            (LOOP_MS, assembled),
        ]),
        keyframes("world", [(0, "opacity:1"), (RESULT_MS, "opacity:1"),
                            (result_visible, "opacity:.25"), (LOOP_MS, "opacity:.25")]),
        keyframes("result", [
            (0, "opacity:0;transform:translateY(4px)"),
            (RESULT_MS, "opacity:0;transform:translateY(4px)"),
            (result_visible, "opacity:1;transform:translateY(0)"),
            (LOOP_MS, "opacity:1;transform:translateY(0)"),
        ]),
        keyframes("restart-progress", [(0, "transform:scaleX(1)"), (result_visible, "transform:scaleX(1)"),
                                       (reset_start, "transform:scaleX(0)"), (LOOP_MS, "transform:scaleX(0)")]),
        keyframes("gravel", [(0, "transform:translateX(0)"), (PLAY_START, "transform:translateX(0)"),
                             (CRASH_MS, "transform:translateX(-1040px)"), (LOOP_MS, "transform:translateX(-1040px)")]),
    ]
    times = {0, PLAY_MS, *range(0, PLAY_MS, 120)}
    lift = [(0, "transform:translateY(0)")]
    for obstacle in OBSTACLES:
        if obstacle.response == "jump":
            start = obstacle.contact_ms - JUMP_BEFORE
            end = obstacle.contact_ms + JUMP_AFTER
            times.update((start, end))
            for time in (*range(start, end, 35), end):
                lift.append((PLAY_START + time, f"transform:translateY({-jump_height(time):.2f}px)"))
        elif obstacle.response == "duck":
            times.update((obstacle.contact_ms - DUCK_BEFORE, obstacle.contact_ms + DUCK_AFTER))
    styles.append(keyframes("lift", lift + [(LOOP_MS, "transform:translateY(0)")]))

    for pose in POSES:
        changes = [(0, "visibility:visible" if pose == "stride-a" else "visibility:hidden")]
        for time in sorted(times):
            prop = "visibility:visible" if pose_at(time) == pose else "visibility:hidden"
            if prop != changes[-1][1]:
                changes.append((PLAY_START + time, prop))
        styles.extend([
            f".{pose}{{animation-name:{pose}}}",
            keyframes(pose, changes + [(LOOP_MS, changes[-1][1])]),
        ])

    for index, obstacle in enumerate(OBSTACLES):
        start = f"transform:translateX({obstacle_x(obstacle, 0):.2f}px)"
        stop = f"transform:translateX({obstacle_x(obstacle, PLAY_MS):.2f}px)"
        styles.append(keyframes(f"obstacle-{index}", [
            (0, start), (PLAY_START, start), (CRASH_MS, stop), (LOOP_MS, stop),
        ]))
    return styles


def calendar_art(cells: Calendar, theme: Theme, width: int) -> tuple[str, str]:
    rows = max(row for row, _ in cells) + 1
    columns = max(col for _, col in cells) + 1
    left = (width - ((columns - 1) * STEP + CELL)) // 2
    top = (HEIGHT - ((rows - 1) * STEP + CELL)) // 2
    blanks = []
    green = []
    sources = []
    for (row, col), (level, _date) in sorted(cells.items(), key=lambda item: (item[0][1], item[0][0])):
        x, y = left + col * STEP, top + row * STEP
        colour = theme.levels[level]
        square = f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="{RADIUS}" fill="{colour}"/>'
        if level:
            green.append(square)
            sources.append((x, y, colour))
        else:
            blanks.append(square)

    calendar = (
        f'<g stroke="{theme.border}" stroke-width="1">'
        f'<g class="animated inactive">{"".join(blanks)}</g>'
        f'<g class="animated active">{"".join(green)}</g></g>'
    )
    if not sources:
        return calendar, ""

    parts = sorted(
        (x + offset, y, shade)
        for x, y, span, shade in pixel_runs(POSES["stride-a"], DINO_PIXEL)
        for offset in range(0, span, DINO_PIXEL)
    )
    particles = []
    count = max(len(sources), len(parts))
    for index in range(count):
        source = index * len(sources) // count
        sx, sy, colour = sources[source]
        x, y, shade = parts[index * len(parts) // count]
        tx, ty = DINO_X + x, GROUND + y
        # Extra pieces emerge from their source tile after it starts moving.
        copy = " particle-copy" if index > 0 and source == (index - 1) * len(sources) // count else ""
        style = (
            f"--sx:{sx}px;--sy:{sy}px;--tx:{tx}px;--ty:{ty}px;"
            f"--from:{colour};--to:{theme.dinosaur[shade]}"
        )
        particles.append(
            f'<rect class="animated particle{copy}" width="{DINO_PIXEL}" height="{DINO_PIXEL}" style="{style}"/>'
        )
    return calendar, (
        f'<g class="animated particles" stroke="{theme.border}" stroke-width="1">{"".join(particles)}</g>'
    )


def result_art(theme: Theme, width: int) -> str:
    center = width // 2
    return (
        f'<g transform="translate({center} 30)">'
        '<g class="animated result" font-family="ui-monospace,monospace" text-anchor="middle">'
        f'<path d="M-135 0H135L142 7V73L135 80H-135L-142 73V7Z"'
        f' fill="{theme.result_surface}" stroke="{theme.result_border}" stroke-width="1.5"/>'
        f'<text x="0" y="33" fill="{theme.text}" font-size="28" font-weight="700" letter-spacing="3">GAME OVER</text>'
        f'<text x="0" y="56" fill="{theme.text}" font-size="22">Restarting</text>'
        '<g transform="translate(-65 66)">'
        f'<rect width="130" height="4" fill="{theme.result_border}" opacity=".6"/>'
        f'<rect class="animated restart-progress" width="130" height="4" fill="{theme.dinosaur["g"]}"/>'
        '</g></g></g>'
    )


def scene_art(theme: Theme, width: int) -> str:
    track = (
        f'<path d="M12 {GROUND}H{width - 12}" stroke="{theme.track}"/>'
        f'<g class="animated gravel" opacity=".48" fill="{theme.track}">'
        f'<rect x="0" y="{GROUND + 3}" width="{width + 1040}" height="9" fill="url(#track)"/></g>'
    )
    dinosaur = "".join(
        f'<g class="animated pose {pose}">{pixel_art(rows, DINO_PIXEL, theme.dinosaur)}</g>'
        for pose, rows in POSES.items()
    )
    obstacles = []
    for index, obstacle in enumerate(OBSTACLES):
        if obstacle.kind == "bird":
            body = (
                f'<g class="wing-up">{pixel_art(BIRD_UP, 3, theme.bird)}</g>'
                f'<g class="wing-down">{pixel_art(BIRD_DOWN, 3, theme.bird)}</g>'
            )
            y = GROUND - 40
        else:
            body = pixel_art(CACTUS, 4, theme.plants)
            if obstacle.kind == "cactus-pair":
                body += f'<g transform="translate(30)">{pixel_art(CACTUS, 3, theme.plants)}</g>'
            y = GROUND
        obstacles.append(
            f'<g transform="translate(0 {y})"><g class="animated obstacle" style="animation-name:obstacle-{index}">'
            f"{body}</g></g>"
        )
    return (
        f'<g class="animated scene"><g class="animated world">{track}<g class="pixel">{"".join(obstacles)}'
        f'<g transform="translate({DINO_X} {GROUND})"><g class="animated lift">{dinosaur}</g></g></g></g>'
        f'{result_art(theme, width)}</g>'
    )


def render(cells: Calendar, theme: Theme) -> str:
    width = max(MIN_WIDTH, max(col for _row, col in cells) * STEP + CELL)
    calendar, particles = calendar_art(cells, theme, width)
    styles = "".join(motion_styles())
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{HEIGHT}" viewBox="0 0 {width} {HEIGHT}"'
        f' style="--loop:{LOOP_MS}ms" role="img" aria-labelledby="title description">'
        f'<title>Marcelo Franco’s GitHub contribution calendar becomes a dinosaur</title>'
        f'<desc>Green contribution squares form a pixel dinosaur that jumps over cacti and ducks under birds.'
        f' After the last collision, a game over panel shows when the calendar will return.</desc>'
        f"<style>{styles}</style>"
        f'<defs><pattern id="track" width="104" height="9" patternUnits="userSpaceOnUse" fill="{theme.track}">'
        '<path d="M12 2h7v1h-7zM38 5h4v1h-4zM61 3h8v1h-8zM91 7h3v1h-3z"/></pattern></defs>'
        f"{calendar}{scene_art(theme, width)}{particles}</svg>\n"
    )


def main() -> None:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "assets")
    username = sys.argv[2] if len(sys.argv) > 2 else "mbcfranco"
    cells = fetch_calendar(username)
    output.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        (output / f"contribution-dino-{name}.svg").write_text(render(cells, theme), encoding="utf-8")
    print(f"{len(cells)} calendar days, {LOOP_MS / 1000:g}s per loop")


if __name__ == "__main__":
    main()
