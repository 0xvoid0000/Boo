"""Behaviour timing, short-term reactions and coarse, local perch preferences."""

import math
import random

from gestures import ease

DURATION = {
    "spark": 3.65,
    "attention": 4.2,
    "dodge": 2.4,
    "sneeze": 1.85,
    "wink": 1.65,
    "wind": 1.12,
    "flop": 4.1,
    "yawn": 2.1,
    "stretch": 1.8,
    "inspect": 2.4,
}


def bound(x, low, high):
    return max(low, min(x, high))


class Personality:
    def __init__(self, work):
        self.work = work
        self.zones = [0] * 20
        self.pets = 0
        self.dirty = False
        self.last_throw = -100
        self.grudge = self.dodge_after = self.flop_after = 0
        self.fake = False
        self.action = ""
        self.start = self.elapsed = 0.0
        self.side = 1
        self.focus = None
        self.spark = (0.0, 0.0)
        self.tricks = []
        self.trick_after = random.uniform(12, 21)
        self.ask_after = random.uniform(35, 55)
        self.pointer_moved = 0.0
        self.watch_after = 1.0
        self.windows = None
        self.last_caret = None
        self.watch_key = None
        self.last_drag = None
        self.gust_after = 0.0

    def zone(self, x, y):
        l, t, r, b = self.work
        return bound(int(5 * (x - l) / max(1, r - l)), 0, 4) + 5 * bound(
            int(4 * (y - t) / max(1, b - t)), 0, 3
        )

    def like(self, m, amount):
        i = self.zone(m.x, m.y)
        self.zones = [max(0, v - 1) for v in self.zones]
        self.zones[i] = min(24, self.zones[i] + amount + 1)
        self.dirty = True

    def favorite(self, edge):
        # A wide window can span several remembered areas.
        l, _, r, _ = self.work
        candidates = (
            bound(l + (r - l) * (i + 0.5) / 5, edge.left, edge.right) for i in range(5)
        )
        return max((self.zones[self.zone(x, edge.y)], x) for x in candidates)

    def preference(self, edge):
        return 1 + self.favorite(edge)[0] / 8

    def interact(self, m):
        self.ask_after = m.time + random.uniform(55, 85) - min(14, self.pets * 0.7)

    def stroke(self, m):
        self.pets += 1
        self.like(m, 8)
        self.grudge = max(0, self.grudge - 22)
        self.interact(m)

    def fling(self, m, speed):
        if m.time - self.last_throw < 45:
            self.grudge = m.time + 48
        self.last_throw = m.time
        self.fake = speed >= 1350 and m.time >= self.flop_after

    def cancel(self):
        self.action = ""
        self.focus = None
        self.watch_key = None
        self.elapsed = 0.0
        self.spark = (0.0, 0.0)
        self.fake = False

    def begin(self, m, name):
        self.cancel()
        self.action = name
        self.start = m.time
        l, t, r, b = self.work
        self.side = 1 if m.x < (l + r) / 2 else -1
        self.origin = (m.x, m.y)
        m.recover(DURATION[name] + (3 if name != "inspect" else 0.8))
        if name in ("spark", "attention", "dodge"):
            m.mode = "flight"
            m.edge = None
            m.vx = m.vy = 0.0
            self.target = m.cursor
            if name == "dodge":
                self.side = 1 if m.x >= m.cursor[0] else -1
                if not l + 30 < m.x + self.side * 100 < r - 30:
                    self.side *= -1
            if name == "attention":
                self.interact(m)
        if name == "flop":
            self.focus = m.cursor
            self.flop_after = m.time + 40
            m.vx = 0.0
        if name in ("sneeze", "spark", "wink"):
            self.trick_after = m.time + random.uniform(24, 42)

    def try_trick(self, m, name):
        if m.ready and name in ("sneeze", "spark", "wink", "stretch"):
            self.begin(m, name)

    def observe(self, m, windows, dragging, caret, edges):
        """Use only rectangles and the insertion point. No text or key events."""
        if not dragging:
            self.last_drag = None
        elif self.last_drag is None:
            self.last_drag = (m.time, m.cursor)
        previous = self.windows
        changed = windows is not previous
        self.windows = windows
        moved = caret and self.last_caret and caret != self.last_caret
        self.last_caret = caret
        if moved:
            m.nap_after = max(m.nap_after, m.time + 25)
        if m.mode not in ("hover", "sit"):
            return
        if self.action == "inspect":
            if self.watch_key:
                for key, (x, y, right, _) in windows:
                    if self.watch_key == key:
                        self.focus = ((x + right) / 2, y)
                        break
            elif caret:
                self.focus = caret
        if not (m.ready or self.action == "inspect"):
            return
        l, t, r, b = self.work
        if changed and previous is not None:
            old = dict(previous)
            for key, (x, y, right, bottom) in windows:
                if right <= l or x >= r or bottom <= t or y >= b:
                    continue
                if key not in old:
                    if not dragging and m.ready and m.time >= self.watch_after:
                        self.begin(m, "inspect")
                        self.watch_key = key
                        self.focus = ((x + right) / 2, y)
                        self.watch_after = m.time + 10
                        ledge = next((e for e in edges if e.key == key), None)
                        if ledge and m.mode == "hover":
                            m.edge = ledge
                            m.goal = (ledge.left + ledge.right) / 2
                            m.until = m.time + random.uniform(6, 11)
                        break
                    continue
                ox, oy, ex, ey = old[key]
                dx, dy = x - ox, y - oy
                if not (dx or dy):
                    continue
                if abs(right - ex - dx) > 3 or abs(bottom - ey - dy) > 3:
                    continue
                # Require a real drag across or beside the ghost, excluding resizes.
                if dragging and m.time >= self.gust_after and math.hypot(dx, dy) >= 12:
                    stamp, (px, py) = self.last_drag
                    mx, my = m.cursor[0] - px, m.cursor[1] - py
                    near = (
                        min(x, ox) - 65 <= m.x <= max(right, ex) + 65
                        and min(y, oy) - 60 <= m.y <= max(bottom, ey) + 60
                        and (
                            min(
                                abs(m.x - x),
                                abs(m.x - right),
                                abs(m.y - y),
                                abs(m.y - bottom),
                                abs(m.x - ox),
                                abs(m.x - ex),
                                abs(m.y - oy),
                                abs(m.y - ey),
                            )
                            < 85
                        )
                    )
                    if (
                        near
                        and mx * dx + my * dy > 0
                        and math.hypot(mx, my) > max(10, 930 * (m.time - stamp))
                    ):
                        self.gust_after = m.time + 6
                        m.throw(
                            bound(dx * 12, -650, 650), -260 + bound(dy * 4, -140, 80)
                        )
                        self.begin(m, "wind")
                        self.side = 1 if dx >= 0 else -1
                        return
                if dragging and m.ready and m.time >= self.watch_after:
                    self.begin(m, "inspect")
                    self.focus = (m.cursor[0], y)
                    self.watch_key = key
                    self.watch_after = m.time + 10
        if dragging and (changed or m.time - self.last_drag[0] > 0.09):
            self.last_drag = (m.time, m.cursor)
        if moved and not dragging and m.ready and m.time >= self.watch_after:
            if l <= caret[0] < r and t <= caret[1] < b:
                self.begin(m, "inspect")
                self.focus = caret
                self.watch_after = m.time + 16

    def decide(self, m, distance, travel, previous_distance):
        if m.time < self.grudge:
            if (
                m.time >= self.dodge_after
                and 36 < distance < 112
                and travel > 1
                and previous_distance > distance + 1
            ):
                self.begin(m, "dodge")
                self.dodge_after = m.time + 13
                return True
            return False
        if m.auto_naps and m.time >= m.nap_after:
            return False
        l, t, r, b = self.work
        cx, cy = m.cursor
        if (
            m.time > self.ask_after
            and m.time - self.pointer_moved > 1.2
            and distance > 80
            and l <= cx < r
            and t <= cy < b
        ):
            self.begin(m, "attention")
            return True
        if m.time > self.trick_after:
            if not self.tricks:
                self.tricks = ["spark", "sneeze", "wink"]
                random.shuffle(self.tricks)
            self.begin(m, self.tricks.pop())
            return True
        return False

    def flight(self, m, dt, edges, buttons):
        t = self.elapsed
        name = self.action
        l, top, r, b = self.work
        x, y = self.origin
        sign = self.side

        def limit(a, c):
            return bound(a, l + 16, r - 16), bound(c, top + 36, b)

        if name == "spark":
            # One curved path sampled at two times keeps the ember just ahead.
            def arc(u):
                q = ease(u / 3.0)
                return limit(
                    x + sign * (187 * q + 14 * math.sin(2 * math.pi * q)),
                    y
                    + (1 if y < top + 135 else -1)
                    * (88 * math.sin(math.pi * q) + 30 * q),
                )

            nx, ny = arc(t - 0.58)
            ax, ay = arc(t)
            self.spark = ax - nx, ay - ny
            self.focus = (ax, ay - 18)
        elif name == "attention":
            if buttons or math.dist(self.target, m.cursor) > 90:
                self.cancel()
                m.choose(edges)
                return
            cx, cy = self.target
            self.focus = self.target
            side = -1 if cx > (l + r) / 2 else 1
            reach = ease(t / 2.25)
            wave = math.sin(math.pi * bound((t - 2.25) / 1.75, 0, 1)) ** 2
            # Approach from the current side so he never sweeps through the pointer.
            if l + 75 < cx < r - 75:
                side = 1 if x >= cx else -1
            nx = x + (cx + side * 54 - x) * reach + side * wave * 9 * math.sin(t * 10)
            ny = (
                y
                + (cy + 18 - y) * reach
                - 38 * math.sin(math.pi * reach)
                - wave * (12 + 11 * math.sin(t * 10))
            )
        else:
            self.focus = m.cursor
            jump = ease(t / 0.44)
            ease_back = ease((t - 1.0) / 1.4)
            nx = x + sign * (105 * jump - 62 * ease_back)
            ny = y - 35 * math.sin(math.pi * jump) - 14 * (jump - ease_back)
        nx, ny = limit(nx, ny)
        m.vx, m.vy = (nx - m.x) / dt, (ny - m.y) / dt
        m.x, m.y = nx, ny
        if t >= DURATION[name]:
            self.cancel()
            m.choose(edges)

    def advance(self, m, dt, edges, buttons):
        if not self.action:
            return False
        old = self.elapsed
        self.elapsed = m.time - self.start
        if m.mode == "flight":
            self.flight(m, dt, edges, buttons)
            return True
        if self.action == "flop":
            self.focus = m.cursor
        if self.action == "sneeze" and old < 0.93 <= self.elapsed:
            side = self.side
            m.throw(side * 225, -205)
        if self.elapsed >= DURATION[self.action]:
            nap = self.action == "yawn" and m.auto_naps and m.time >= m.nap_after
            self.cancel()
            if nap and m.mode == "sit":
                m.nap = True
                m.land(m.edge)
        return False
