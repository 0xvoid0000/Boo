import math
import unittest

from motion import Motion, Edge

WORK = (0, 0, 1200, 760)
FLOOR = Edge("floor", 16, 1184, 760)
TOP = Edge("win:1", 116, 684, 250)
EDGES = [FLOOR, TOP]


class PersonalityTests(unittest.TestCase):
    def setUp(self):
        self.m = Motion(WORK)
        self.m.x = 340
        self.m.land(TOP)
        self.m.cursor = (840, 400)

    def frames(self, count, **kwargs):
        for _ in range(count):
            self.m.step(1 / 60, WORK, EDGES, self.m.cursor, **kwargs)

    def test_dramatic_impact_waits_for_landing(self):
        m = self.m
        m.grab()
        m.y = 100
        m.release(0, 1560)
        self.frames(8)
        self.assertEqual(m.mode, "fall")
        self.assertFalse(m.mind.action)
        self.frames(70)
        self.assertEqual(m.mind.action, "flop")
        self.assertFalse(m.sleeping)
        self.assertFalse(m.angry)
        m.hunt(True)
        self.assertEqual(m.mode, "sit")
        self.frames(250)
        self.assertFalse(m.mind.action)
        m.grab()
        m.release(0, 1560)
        self.frames(10)
        self.assertGreater(m.angry, m.time)

    def test_grudge_approach_and_forgiveness(self):
        m = self.m
        for _ in range(2):
            m.grab()
            m.release(0, 840)
            self.frames(450)
        self.assertGreater(m.mind.grudge, m.time)
        m.step(0.016, WORK, EDGES, (430, 230))
        self.assertEqual(m.mind.action, "dodge")
        self.frames(30)
        away = m.x
        self.assertLess(away, 270)
        self.frames(125)
        self.assertGreater(m.x, away)
        m.mind.stroke(m)
        m.mind.stroke(m)
        self.assertLess(m.mind.grudge, m.time)

    def test_perch_memory(self):
        m = self.m
        other = Edge("win:2", 900, 1000, 250)
        m.mind.stroke(m)
        self.assertEqual(m.mind.pets, 1)
        self.assertGreater(m.mind.preference(TOP), m.mind.preference(other))
        self.assertTrue(m.mind.dirty)

    def test_ember_leads_then_rejoins_at_multiple_rates(self):
        results = []
        for hz in (30, 60, 120):
            m = Motion(WORK)
            m.mind.try_trick(m, "spark")
            distances = []
            while m.mode == "flight" and len(distances) < hz * 4:
                m.step(1 / hz, WORK, EDGES, (0, 0))
                distances.append(math.hypot(*m.mind.spark))
                self.assertTrue(16 <= m.x <= 1184 and 36 <= m.y <= 760)
            self.assertGreater(max(distances), 35)
            self.assertLess(max(distances), 90)
            self.assertEqual(distances[-1], 0)
            self.assertEqual(m.mode, "hover")
            results.append(m.x)
        self.assertLess(max(results) - min(results), 5)

    def test_attention_stops_when_busy(self):
        m = self.m
        m.mind.ask_after = 0
        self.frames(30)
        self.assertFalse(m.mind.action)
        self.frames(44)
        self.assertEqual(m.mind.action, "attention")
        self.frames(140)
        self.assertAlmostEqual(m.x, 840 - 54, delta=3)
        self.frames(1, buttons=True)
        self.assertFalse(m.mind.action)
        self.assertEqual(m.mode, "hover")

    def test_sneeze_delayed_recoil(self):
        m = self.m
        m.mind.try_trick(m, "sneeze")
        self.frames(48)
        self.assertEqual(m.x, 340)
        self.frames(13)
        self.assertGreater(m.x, 350)
        self.assertLess(m.y, 250)
        self.frames(90)
        self.assertFalse(m.angry)
        self.assertFalse(m.mind.action)

    def test_window_motion_requires_drag_without_resize(self):
        for drag, resize, wind in (
            (True, False, True),
            (True, True, False),
            (False, False, False),
        ):
            m = Motion(WORK)
            m.x = 340
            m.land(TOP)
            m.step(
                0.05,
                WORK,
                EDGES,
                (200, 260),
                buttons=drag,
                dragging=drag,
                windows=[("win:1", (100, 250, 700, 600))],
            )
            m.step(
                0.05,
                WORK,
                EDGES,
                (280, 260),
                buttons=drag,
                dragging=drag,
                windows=[("win:1", (180, 250, 700 if resize else 780, 600))],
            )
            self.assertEqual(m.mind.action == "wind", wind)
            if wind:
                self.assertGreater(m.vx, 0)
                self.assertLess(m.vy, 0)
                self.assertFalse(m.thrown)

    def test_curiosity_and_sleep_priority(self):
        m = self.m
        m.time = 2
        self.frames(1, windows=[])
        self.frames(1, windows=[("win:1", (100, 250, 700, 600))])
        self.assertEqual(m.mind.focus, (400, 250))
        self.frames(220)
        m.rest()
        self.frames(1, windows=[], caret=(40, 40))
        self.frames(1, windows=[("win:2", (300, 340, 790, 620))], caret=(70, 40))
        self.assertTrue(m.sleeping)
        self.assertFalse(m.mind.action)
        m.wake_at = m.time
        self.frames(1)
        self.assertEqual(m.mind.action, "stretch")

    def test_caret_and_interruptions(self):
        m = self.m
        m.time = 2
        self.frames(1, windows=[], caret=(20, 30))
        self.frames(1, windows=[], caret=(26, 30))
        self.assertEqual(m.mind.focus, (26, 30))
        m.grab()
        self.assertFalse(m.mind.action)
        self.assertIsNone(m.mind.focus)
        m.carry()
        m.mind.try_trick(m, "wink")
        self.assertFalse(m.mind.action)
