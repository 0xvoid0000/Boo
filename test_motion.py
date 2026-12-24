import math
import unittest
from motion import Burden, Edge, Motion, Shake, Suspension, edges_for, release_velocity

WORK = (0, 0, 1200, 760)
FLOOR = Edge("floor", 16, 1184, 760)
TOP = Edge("win:1", 120, 680, 250)


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.m = Motion(WORK)
        self.m.x, self.m.y = 340, 200

    def run_for(self, frames, edges=(FLOOR, TOP)):
        for _ in range(frames):
            self.m.step(1 / 60, WORK, edges, (0, 0))

    def test_hanging_and_escape(self):
        for hz in (30, 60, 120):
            for offset in (-13, 13):
                body = Suspension(offset, -7)
                body.next_pull = 1
                for _ in range(hz):
                    body.step(1 / hz, (0, 0))
                self.assertAlmostEqual(body.x, offset, delta=0.2)
                self.assertAlmostEqual(body.y, -7 + 670 / 198, delta=0.2)
                first = body.side
                body.pull_x = first * 0.8
                body.pull_y = 0.6
                peak = 0
                for _ in range(hz):
                    body.step(1 / hz, (0, 0))
                    peak = max(peak, (body.x - offset) * first)
                self.assertGreater(peak, 2)
                self.assertEqual(body.side, -first)
                self.assertAlmostEqual(body.x, offset, delta=0.2)

    def test_shaking_overrides_struggle(self):
        body = Suspension(5, 10)
        body.next_pull = 0
        for _ in range(30):
            body.step(1 / 60, (0, 0), dizzy=True)
            self.assertEqual(body.effort, 0)
            self.assertEqual(body.x, 5)

    def test_rejected_control_cannot_support_sleep(self):
        control = Edge("ui:1:box", 100, 420, 270)
        self.m.land(control)
        self.m.rest()
        self.run_for(1, [FLOOR])
        self.assertEqual(self.m.mode, "fall")
        self.assertGreater(self.m.y, control.y)

    def test_invisible_box_and_text_are_not_edges(self):
        from desktop import boundary_offset

        dark = [0x171717] * 20
        light = [0x404040] * 20
        self.assertIsNone(boundary_offset([dark] * 8))
        self.assertIsNone(boundary_offset([dark] * 4 + [dark[:10] + light[10:]] * 4))
        self.assertEqual(boundary_offset([dark] * 4 + [light] * 4), 0)
        self.assertEqual(boundary_offset([dark] * 3 + [light] + [dark] * 4), -1)

    def test_ledge_strip_readback(self):
        import win32gui as g
        from unittest.mock import patch
        from desktop import visible_controls

        screen = g.GetDC(0)
        dc = g.CreateCompatibleDC(screen)
        bmp = g.CreateCompatibleBitmap(screen, 400, 260)
        old = g.SelectObject(dc, bmp)
        brush = g.CreateSolidBrush(0xDDCCAA)
        g.FillRect(dc, (0, 110, 400, 230), brush)
        try:
            with patch("desktop.win32gui.GetDC", return_value=dc), patch(
                "desktop.win32gui.ReleaseDC"
            ):
                result = visible_controls(
                    (0, 0, 400, 260),
                    [
                        ("visible", 20, 110, 300),
                        ("empty", 20, 80, 300),
                        ("offset", 20, 112, 300),
                    ],
                )
                self.assertEqual(
                    result, [("visible", 20, 110, 300), ("offset", 20, 110, 300)]
                )
        finally:
            g.DeleteObject(brush)
            g.SelectObject(dc, old)
            g.DeleteObject(bmp)
            g.DeleteDC(dc)
            g.ReleaseDC(0, screen)

    def test_release(self):
        samples = [(0.0, 0, 0), (0.03, 100, 100), (0.06, 200, 200)]
        self.assertAlmostEqual(math.hypot(*release_velocity(samples, 0.06)), 1850)
        self.assertEqual(release_velocity(samples + [(0.28, 200, 200)], 0.28), (0, 0))

    def test_fast_drop(self):
        self.m.throw(0, 1550)
        self.run_for(3)
        self.assertLess(self.m.vy, 0)
        self.run_for(105)
        self.assertEqual(self.m.edge, TOP)
        self.assertEqual(self.m.y, 250)

    def test_upward_passes_through(self):
        self.m.y = 320
        self.m.throw(0, -760)
        self.run_for(14)
        self.assertLess(self.m.y, 250)
        self.run_for(120)
        self.assertEqual(self.m.edge, TOP)

    def test_sleep_wake(self):
        self.m.rest()
        self.run_for(30)
        self.assertEqual(self.m.mode, "sleep")
        for pos in [(340, 230), (130, 700), (343, 231), (345, 227)]:
            self.m.step(0.016, WORK, [FLOOR, TOP], pos)
            self.assertTrue(self.m.sleeping)
        self.m.tag()
        self.assertFalse(self.m.sleeping)
        self.assertLess(self.m.vy, 0)

    def test_follow_then_drop(self):
        self.m.land(TOP)
        self.run_for(2, [FLOOR, Edge(TOP.key, 135, 695, 275)])
        self.assertAlmostEqual(self.m.x, 355, delta=1)
        self.assertEqual(self.m.y, 275)
        self.run_for(1, [FLOOR])
        self.assertGreater(self.m.vy, 0)
        self.run_for(120, [FLOOR])
        self.assertEqual(self.m.edge, FLOOR)

    def test_covered_window(self):
        wins = [("win:1", (310, 100, 460, 550)), ("win:2", (100, 230, 680, 580))]
        edges = edges_for(WORK, wins, [])
        self.assertEqual(
            edges[2:], [Edge("win:2", 116, 294, 230), Edge("win:2", 476, 664, 230)]
        )

    def test_controls(self):
        wins = [("win:1", WORK)]
        items = [("win:1", "ui:1", 100, 350, 300)]
        self.assertEqual(
            edges_for(WORK, wins, items), [FLOOR, Edge("ui:1", 116, 284, 350)]
        )
        self.assertEqual(edges_for(WORK, wins, items, True), [FLOOR])

    def test_sleep_ignores_nearby_clicks(self):
        self.m.land(FLOOR)
        self.m.rest()
        self.m.cursor = (380, 730)
        for _ in range(200):
            self.m.step(0.08, WORK, [FLOOR], (380, 730), True)
        self.assertEqual(self.m.mode, "sleep")
        self.m.grab()
        self.assertEqual(self.m.mode, "held")

    def test_short_automatic_nap_after_quiet_period(self):
        m = self.m
        self.assertTrue(240 <= m.nap_after <= 420)
        m.time = m.nap_after
        m.play_after = m.time + 90
        m.land(FLOOR)
        m.until = 0
        m.cursor = (0, 0)
        self.run_for(1, [FLOOR])
        self.assertEqual(m.mind.action, "yawn")
        self.run_for(128, [FLOOR])
        self.assertTrue(m.sleeping)
        self.assertTrue(19.9 <= m.wake_at - m.time <= 40)
        self.assertGreaterEqual(m.nap_after - m.wake_at, 240)
        self.run_for(2450, [FLOOR])
        self.assertFalse(m.sleeping)

    def test_activity_defers_nap_and_manual_rest_overrides_toggle(self):
        m = self.m
        m.land(FLOOR)
        m.nap_after = m.until = 0
        self.run_for(1, [FLOOR])
        self.assertGreaterEqual(m.nap_after, m.time + 25)
        m.land(FLOOR)
        m.auto_naps = False
        m.nap_after = m.until = 0
        self.run_for(1, [FLOOR])
        self.assertFalse(m.sleeping)
        m.land(FLOOR)
        m.rest()
        self.assertTrue(m.sleeping)

    def test_sleep_follows_window_until_lost(self):
        self.m.land(TOP)
        self.m.rest()
        self.run_for(3, [FLOOR, Edge(TOP.key, 140, 700, 330)])
        self.assertEqual(self.m.mode, "sleep")
        self.assertEqual(self.m.y, 330)
        self.run_for(1, [FLOOR])
        self.assertEqual(self.m.mode, "fall")
        self.assertFalse(self.m.sleeping)
        self.assertGreater(self.m.surprise, self.m.time)
        self.run_for(120, [FLOOR])
        self.assertEqual(self.m.mode, "sit")
        self.assertEqual(self.m.edge, FLOOR)

    def test_dream_then_wake_naturally(self):
        self.m.land(TOP)
        self.m.rest()
        self.m.next_dream = 0.2
        self.m.wake_at = 0.8
        self.run_for(20)
        self.assertTrue(self.m.sleeping)
        self.assertGreater(self.m.dream_start, 0)
        self.run_for(40)
        self.assertEqual(self.m.mode, "sit")
        self.assertEqual(self.m.edge, TOP)

    def stroke(self, pressed=False):
        self.m.cursor = (329, 223)
        for x in [*range(330, 352), *range(350, 328, -1), *range(330, 352)]:
            self.m.step(1 / 90, WORK, [FLOOR, TOP], (x, 223), buttons=pressed)

    def test_strokes_are_interruptible(self):
        self.m.land(TOP)
        self.stroke()
        self.assertGreater(self.m.content_until, self.m.time)
        self.assertGreater(self.m.trust, 0)
        self.m.grab()
        self.assertEqual(self.m.mode, "held")
        self.assertEqual(self.m.content_until, 0)
        self.m.release(930, 0)
        self.assertTrue(self.m.thrown)
        self.assertLess(self.m.trust, 0)

    def test_strokes_ignore_pressed_button_and_sleep(self):
        self.m.land(TOP)
        self.stroke(True)
        self.assertEqual(self.m.trust, 0)
        self.m.rest()
        self.stroke()
        self.assertTrue(self.m.sleeping)
        self.assertEqual(self.m.trust, 0)

    def test_peek_tracks_window_and_returns(self):
        self.m.land(TOP)
        self.m.peek_after = 0
        self.run_for(50)
        self.assertEqual(self.m.mode, "peek")
        self.assertGreater(self.m.y, TOP.y + 20)
        moved = Edge(TOP.key, 150, 710, 270)
        self.run_for(1, [FLOOR, moved])
        self.assertAlmostEqual(self.m.x, 370)
        self.run_for(245, [FLOOR, moved])
        self.assertEqual(self.m.mode, "sit")
        self.assertEqual(self.m.y, 270)

    def test_surf_recovers(self):
        self.m.land(TOP)
        moved = Edge(TOP.key, 155, 715, 254)
        self.run_for(1, [FLOOR, moved])
        self.assertGreater(self.m.surf, 0.6)
        self.assertGreater(self.m.heave, 0)
        self.run_for(60, [FLOOR, moved])
        self.assertLess(self.m.surf, 0.01)

    def test_hunt_and_retreat(self):
        self.m.land(TOP)
        self.m.hunt_after = 0
        self.m.cursor = (492, 230)
        for _ in range(90):
            self.m.step(1 / 60, WORK, [FLOOR, TOP], (490, 230))
        self.assertEqual(self.m.mode, "hunt")
        self.assertGreater(self.m.x, 420)
        self.assertLess(self.m.y, TOP.y - 10)
        for _ in range(30):
            self.m.step(1 / 60, WORK, [FLOOR, TOP], (490, 230))
        self.assertEqual(self.m.mode, "hover")

    def test_distant_manual_hunt(self):
        self.m.trust = -1
        self.m.hunt(manual=True)
        for _ in range(300):
            self.m.step(1 / 60, WORK, [FLOOR, TOP], (1140, 510))
            if self.m.mode != "hunt":
                break
        self.assertEqual(self.m.mode, "hover")
        self.assertAlmostEqual(math.hypot(self.m.x - 1140, self.m.y - 528), 29, delta=1)

    def test_manual_hunt_does_not_wake(self):
        self.m.land(TOP)
        self.m.rest()
        self.m.hunt(manual=True)
        self.assertTrue(self.m.sleeping)

    def test_wider_hunt_trigger(self):
        self.m.land(TOP)
        self.m.hunt_after = 0
        self.m.cursor = (822, 230)
        self.m.step(1 / 60, WORK, [FLOOR, TOP], (840, 230))
        self.assertEqual(self.m.mode, "hunt")
        self.m.step(1 / 60, WORK, [FLOOR, TOP], (840, 230), buttons=True)
        self.assertEqual(self.m.mode, "hover")

    def test_cautious_after_throws(self):
        for _ in range(3):
            self.m.grab()
            self.m.release(840, 0)
        self.m.land(TOP)
        self.m.hunt_after = 0
        self.m.cooldown = 0
        self.m.cursor = (492, 230)
        self.m.step(1 / 60, WORK, [FLOOR, TOP], (490, 230))
        self.assertEqual(self.m.mode, "sit")

    def test_shake_temporary_and_overrides_throw(self):
        shake = Shake(0, 0, 0)
        self.assertFalse(shake.move(3, 1, 0.01))
        turns = [
            shake.move(x, 0, 0.09 * i) for i, x in enumerate([55, -20, 65, -45], 1)
        ]
        self.assertEqual(turns, [False, False, False, True])
        self.m.grab()
        self.m.dizzy = 3.2
        self.m.release(1400, 0)
        self.run_for(210)
        self.assertLess(self.m.dizzy, self.m.time)
        self.assertEqual(self.m.angry, 0)

    def test_only_fling_arms_tantrum(self):
        for release, speed, angry in [
            (False, 1500, False),
            (True, 120, False),
            (True, 900, True),
        ]:
            m = Motion(WORK)
            m.x, m.y = 340, 200
            (m.release if release else m.throw)(0, speed)
            self.assertEqual(m.angry, 0)
            for _ in range(60):
                m.step(1 / 60, WORK, [FLOOR, TOP], (0, 0))
            self.assertEqual(m.angry > m.time, angry)

    def test_gentle_settle(self):
        self.m.edge = TOP
        self.m.y = 240
        self.m.rest()
        self.run_for(20)
        self.assertTrue(240 < self.m.y < 250)
        self.run_for(30)
        self.assertEqual(self.m.mode, "sleep")
        self.assertEqual(self.m.angry, 0)

    def test_hops(self):
        self.m.land(TOP)
        self.m.play()
        self.run_for(12)
        self.assertLess(self.m.y, TOP.y - 20)
        self.run_for(80)
        self.assertEqual(self.m.mode, "sit")
        self.assertEqual(self.m.y, TOP.y)
        self.assertEqual(self.m.angry, 0)

    def test_no_overdue_play_on_waking(self):
        m = self.m
        m.land(TOP)
        m.rest()
        m.wake_at = 0.1
        m.play_after = m.hunt_after = m.peek_after = 0
        for _ in range(300):
            m.step(1 / 60, WORK, [FLOOR, TOP], (435, 230), clicked=True)
            self.assertIn(m.mode, ("sleep", "sit"))
        self.assertFalse(m.ready)
        self.run_for(80)
        self.assertTrue(m.ready)

    def test_tantrum_and_recovery_have_priority(self):
        m = self.m
        m.release(0, 980)
        self.run_for(60)
        self.assertGreater(m.angry, m.time)
        m.play_after = m.hunt_after = m.peek_after = 0
        for _ in range(220):
            m.hunt(manual=True)
            m.peek()
            m.play()
            m.rest()
            m.step(1 / 60, WORK, [FLOOR, TOP], (422, 228), clicked=True)
            self.assertEqual(m.mode, "sit")
        self.assertLess(m.angry, m.time)
        self.assertFalse(m.ready)

    def test_carrier_takes_priority_and_recovers(self):
        m = self.m
        m.land(TOP)
        m.rest()
        m.carry()
        m.hunt(True)
        m.rest()
        m.tag()
        m.play()
        self.assertEqual(m.mode, "carry")
        self.assertFalse(m.sleeping)
        m.unload()
        self.assertFalse(m.ready)
        self.run_for(260)
        self.assertTrue(m.ready)

    def test_pickup_follow_wait_and_impatience(self):
        light = Burden(1, 0)
        heavy = Burden(8, 10**8)
        for load in (light, heavy):
            self.assertEqual(load.step(0.4, 400, 0, False), (0, 0))
            self.assertEqual(load.stage, "pickup")
        self.assertGreater(
            light.step(1, 400, 0, False)[0], heavy.step(1, 400, 0, False)[0]
        )
        self.assertEqual(light.stage, "follow")
        self.assertEqual(light.step(0.1, 76, 0, False), (0, 0))
        self.assertEqual(light.step(0.1, 100, 0, False), (0, 0))
        self.assertEqual(light.stage, "wait")
        light.step(5, 0, 0, False)
        delay = light.next_fidget - light.age
        self.assertEqual(light.fidget, 1)
        light.step(30, 0, 0, False)
        self.assertLess(light.next_fidget - light.age, delay)
        self.assertEqual(light.impatience, 1)
        self.assertEqual(light.step(0.1, 300, 0, True), (0, 0))
        self.assertGreater(light.step(0.1, 300, 0, False)[0], 0)

    def test_wall(self):
        self.m.x = 1181
        self.m.throw(1600, 0)
        self.run_for(1)
        self.assertTrue(-1600 < self.m.vx < 0)


if __name__ == "__main__":
    unittest.main()
