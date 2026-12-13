import unittest
import xml.etree.ElementTree as ET

import contribution_dino as dino


def rectangles(rows, pixel, left=0, baseline=0):
    return [
        (left + x, baseline + y, left + x + width, baseline + y + pixel)
        for x, y, width, _colour in dino.pixel_runs(rows, pixel)
    ]


def overlap(player, obstacle):
    return any(
        pl < ar and al < pr and pt < ab and at < pb
        for pl, pt, pr, pb in player
        for al, at, ar, ab in obstacle
    )


class ContributionDinoTest(unittest.TestCase):
    def test_only_the_last_obstacle_collides(self):
        sprites = {
            pose: rectangles(rows, dino.DINO_PIXEL, dino.DINO_X, dino.GROUND)
            for pose, rows in dino.POSES.items()
        }
        birds = [rectangles(rows, 3, baseline=dino.GROUND - 40) for rows in (dino.BIRD_UP, dino.BIRD_DOWN)]
        cactus = rectangles(dino.CACTUS, 4, baseline=dino.GROUND)
        pair = cactus + rectangles(dino.CACTUS, 3, 30, dino.GROUND)
        obstacles = {"bird": birds, "cactus": [cactus], "cactus-pair": [pair]}

        for obstacle in dino.OBSTACLES:
            with self.subTest(obstacle=obstacle):
                collisions = []
                first = obstacle.contact_ms - 200
                last = min(dino.PLAY_MS, obstacle.contact_ms + 470)
                for time in range(first, last + 1):
                    height = dino.jump_height(time)
                    offset = dino.obstacle_x(obstacle, time)
                    player = [(l, t - height, r, b - height) for l, t, r, b in sprites[dino.pose_at(time)]]
                    if any(
                        overlap(player, [(l + offset, t, r + offset, b) for l, t, r, b in frame])
                        for frame in obstacles[obstacle.kind]
                    ):
                        collisions.append(time)
                self.assertEqual(collisions, [dino.PLAY_MS] if obstacle.response == "hit" else [])

    def test_the_highest_jump_fits_in_the_image(self):
        top = min(t for _l, t, _r, _b in rectangles(dino.POSES["jump"], dino.DINO_PIXEL, baseline=dino.GROUND))
        self.assertGreaterEqual(top - dino.JUMP_HEIGHT, 0)

    def test_only_green_calendar_squares_supply_the_morph(self):
        cells = {(0, 0): (0, ""), (1, 0): (2, ""), (2, 0): (4, "")}
        for theme in dino.THEMES.values():
            with self.subTest(theme=theme):
                svg = ET.fromstring(dino.render(cells, theme))
                groups = {node.get("class"): node for node in svg.iter() if node.get("class")}
                self.assertEqual([square.get("fill") for square in groups["animated inactive"]], [theme.levels[0]])
                self.assertEqual([square.get("fill") for square in groups["animated active"]],
                                 [theme.levels[2], theme.levels[4]])
                source_colours = {
                    node.get("style").split("--from:")[1].split(";")[0]
                    for node in groups["animated particles"]
                }
                self.assertEqual(source_colours, {theme.levels[2], theme.levels[4]})
                primary_particles = [
                    node for node in groups["animated particles"]
                    if "particle-copy" not in node.get("class").split()
                ]
                self.assertEqual(len(primary_particles), len(groups["animated active"]))
                self.assertTrue(all(node.get("width") == node.get("height") for node in groups["animated particles"]))

    def test_empty_activity_still_renders_a_calendar_and_a_runner(self):
        svg = ET.fromstring(dino.render({(0, 0): (0, "")}, dino.THEMES["light"]))
        groups = {node.get("class") for node in svg.iter()}
        self.assertIn("animated inactive", groups)
        self.assertIn("animated scene", groups)
        self.assertNotIn("animated particles", groups)


if __name__ == "__main__":
    unittest.main()
