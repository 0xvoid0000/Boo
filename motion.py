"""Desktop geometry and motion in logical pixels, with the origin at the feet."""

import math
import random
from dataclasses import dataclass
from personality import Personality
from gestures import Strokes, ease, peek_depth

RADIUS = 16
HEIGHT = 36


def clamp(x, lo, hi):
    return max(lo, min(x, hi))


@dataclass(frozen=True)
class Edge:
    key: str
    left: float
    right: float
    y: float

    def contains(self, x):
        return self.left <= x <= self.right


def edges_for(work, windows, controls, quiet=False):
    """Windows arrive front to back. Subtract covered pieces before insetting."""
    l, t, r, b = work
    edges = [Edge("floor", l + RADIUS, r - RADIUS, b)]
    covers = []
    for key, (left, top, right, bottom) in windows:
        candidates = [(key, left, top, right)]
        for owner, uid, x, y, end in controls:
            if (
                owner == key
                and top + 12 <= y < bottom
                and (not quiet or y <= top + 125)
            ):
                candidates.append((uid, max(x, left), y, min(end, right)))
        seen = set()
        for uid, x, y, end in candidates:
            if not t + HEIGHT <= y <= b - 10:
                continue
            parts = [(max(x, l), min(end, r))]
            for a, c, d, f in covers:
                if c > y + 2 or f <= y - HEIGHT:
                    continue
                parts = [
                    piece
                    for start, stop in parts
                    for piece in ((start, min(stop, a)), (max(start, d), stop))
                    if piece[1] - piece[0] >= 2 * RADIUS
                ]
            for start, stop in parts:
                sig = (start, stop, y)
                if stop - start >= 2 * RADIUS and sig not in seen:
                    seen.add(sig)
                    edges.append(Edge(uid, start + RADIUS, stop - RADIUS, y))
        covers.append((left, top, right, bottom))
    return edges


def release_velocity(samples, now):
    recent = [(t, x, y) for t, x, y in samples if now - t <= 0.105]
    if len(recent) < 2:
        return 0.0, 0.0
    t, x, y = recent[0]
    end, u, v = recent[-1]
    dt = max(0.016, end - t)
    speed = math.hypot(u - x, v - y) / dt
    if speed < 95:
        return 0.0, 0.0
    scale = min(1.12, 1850 / speed) / dt
    return (u - x) * scale, (v - y) * scale


class Shake:
    """Detect alternating strokes independently of release velocity smoothing."""

    def __init__(self, x, y, now):
        self.anchor = (x, y)
        self.direction = None
        self.last = now
        self.turns = []

    def move(self, x, y, now):
        dx, dy = x - self.anchor[0], y - self.anchor[1]
        length = math.hypot(dx, dy)
        if length < 15:
            return False
        self.anchor = (x, y)
        dt = now - self.last
        self.last = now
        if dt > 0.18:
            self.direction = None
            self.turns.clear()
        unit = (dx / length, dy / length)
        if (
            self.direction
            and unit[0] * self.direction[0] + unit[1] * self.direction[1] < -0.55
        ):
            self.turns = [t for t in self.turns if now - t < 1.1]
            if not self.turns or now - self.turns[-1] > 0.045:
                self.turns.append(now)
                self.direction = unit
                return len(self.turns) >= 3
        self.direction = unit
        return False


class Suspension:
    """Offset from the actual pickup point, in logical pixels."""

    def __init__(self, x, y):
        self.x = self.rest_x = x
        self.y = self.rest_y = y
        self.vx = self.vy = self.age = self.effort = 0.0
        self.hand = (0.0, 0.0)
        self.next_pull = random.uniform(0.75, 1.15)
        # Start by pulling away from the picked side.
        self.side = (1 if x > 0 else -1) if abs(x) > 3 else random.choice((-1, 1))
        self.plan_pull()

    def plan_pull(self):
        angle = random.uniform(-0.35, 0.85)
        self.pull_x = self.side * math.cos(angle)
        self.pull_y = math.sin(angle)
        self.duration = random.uniform(0.28, 0.42)
        self.strength = random.uniform(1200, 1650)

    def step(self, dt, velocity, dizzy=False):
        du, dv = (new - old for new, old in zip(velocity, self.hand))
        self.hand = velocity
        self.vx -= clamp(0.042 * du, -47, 47)
        self.vy -= clamp(0.033 * dv, -40, 40)
        count = max(1, math.ceil(dt * 180))
        h = dt / count
        for _ in range(count):
            self.age += h
            phase = (self.age - self.next_pull) / self.duration
            if phase >= 1:
                self.next_pull = self.age + random.uniform(1.45, 3.4)
                self.side *= -1
                self.plan_pull()
            self.effort = 0.0
            fx = fy = 0.0
            if not dizzy and 0 < phase < 1:
                # Wind up against the pull, sweep sideways in a short arc,
                # then let the spring settle. Each attempt has a new heading.
                if phase < 0.25:
                    self.effort = -0.26 * math.sin(phase * 4 * math.pi)
                else:
                    self.effort = math.sin(math.pi * (phase - 0.25) / 0.75) ** 2
                arc = (phase - 0.6) * 1.9 * self.side
                drive = self.strength * self.effort
                fx = drive * (self.pull_x - self.pull_y * arc)
                fy = drive * (self.pull_y + self.pull_x * arc)
            # Spring back to the original offset. Gravity only adds a small sag.
            dx, dy = self.x - self.rest_x, self.y - self.rest_y
            stiffness = 198 + max(0, math.hypot(dx, dy) - 6) * 45
            self.vx += h * (fx - stiffness * dx - 19 * self.vx)
            self.vy += h * (fy + 670 - stiffness * dy - 19 * self.vy)
            self.x += h * self.vx
            self.y += h * self.vy


class Burden:
    """Timing and steering for a single delivery, including cancelled handoffs."""

    def __init__(self, count, size):
        self.load = min(
            1, 0.47 + 0.10 * (count - 1) + 0.06 * math.log2(1 + size / 1048576)
        )
        self.age = self.fidget = self.impatience = 0.0
        self.next_fidget = 6.0
        self.stage = "pickup"

    def step(self, dt, dx, dy, down):
        self.age += dt
        distance = math.hypot(dx, dy)
        self.impatience = ease((self.age - 4) / 28)
        if self.age < 0.88:
            return 0.0, 0.0
        # A wider departure radius prevents chasing the hand during retrieval.
        if down or distance < (80 if self.stage == "follow" else 114):
            self.stage = "wait"
            if self.age >= self.next_fidget:
                self.next_fidget = self.age + 5.8 - 3.6 * self.impatience
                self.fidget = 1.0
            else:
                self.fidget = max(0.0, self.fidget - dt / 1.2)
            return 0.0, 0.0
        self.stage = "follow"
        self.fidget = 0.0
        speed = min(890 - 175 * self.load, (distance - 72) * 4) * ease(
            (self.age - 0.88) / 0.38
        )
        return speed * dx / distance, speed * dy / distance


class Motion:
    def __init__(self, work):
        l, t, r, b = work
        self.x, self.y = (l + r) / 2, b - 14
        self.vx = self.vy = self.time = 0.0
        self.mind = Personality(work)
        self.mode = "hover"
        self.edge = None
        self.until = self.dizzy = self.surprise = self.bump = self.angry = 0.0
        self.nap = self.thrown = False
        self.recovery = self.cooldown = self.attention = 0.0
        self.goal = self.x
        self.cursor = (self.x, self.y)
        self.gaze = (0.0, 0.0)
        self.had_ledges = False
        self.play_after = random.uniform(18, 35)
        self.started = 0.0
        self.auto_naps = True
        self.nap_after = random.uniform(240, 420)
        self.wake_at = math.inf
        self.trust = 0.0
        self.strokes = Strokes()
        self.content_until = self.touch_until = 0.0
        self.peek_after = random.uniform(14, 28)
        self.hunt_after = random.uniform(6, 12)
        self.hunt_manual = False
        self.surf = self.heave = 0.0
        self.next_dream = math.inf
        self.dream_start = -10.0

    @property
    def sleeping(self):
        return self.mode == "sleep"

    @property
    def ready(self):
        return (
            self.mode in ("sit", "hover")
            and not self.mind.action
            and not self.nap
            and self.time
            >= max(
                self.recovery,
                self.angry,
                self.dizzy,
                self.surprise,
                self.bump,
                self.content_until,
                self.touch_until,
            )
        )

    def recover(self, seconds):
        end = max(self.time, self.angry, self.dizzy, self.surprise, self.content_until)
        self.recovery = max(self.recovery, end + seconds)
        self.attention = 0.0
        # Stagger overdue impulses so they don't all fire on the first calm frame.
        self.hunt_after = max(self.hunt_after, self.recovery + 1)
        self.peek_after = max(self.peek_after, self.recovery + 3)
        self.play_after = max(self.play_after, self.recovery + 5)

    def carry(self):
        self.grab()
        self.mode = "carry"
        self.started = self.time
        self.attention = 0.0

    def unload(self):
        self.mode = "hover"
        self.edge = None
        self.vx = self.vy = 0.0
        self.nap_after = max(self.nap_after, self.time + 25)
        self.recover(3)

    def remember(self, amount):
        self.trust = clamp(self.trust + amount, -1, 1)

    def tag(self):
        if self.mode in ("held", "carry") or self.time < max(self.angry, self.dizzy):
            return
        self.mind.cancel()
        self.mind.interact(self)
        self.wake_at = math.inf
        self.nap = False
        self.cooldown = 0
        if self.mode == "fall":
            self.surprise = self.time + 0.75
            self.recover(3)
        else:
            self.startle()

    def peek(self):
        if not self.ready or self.mode != "sit" or not self.edge.key.startswith("win:"):
            return
        self.recover(9)
        self.mode = "peek"
        self.started = self.time
        self.peek_after = self.time + random.uniform(45, 88)
        self.vx = self.vy = 0.0

    def hunt(self, manual=False):
        if not self.ready:
            return
        self.recover(12)
        self.mode = "hunt"
        self.started = self.time
        self.hunt_manual = manual
        self.hunt_after = self.time + random.uniform(34, 62) * (1 - 0.28 * self.trust)
        self.attention = self.time + 3
        self.edge = None
        self.launch = None
        self.content_until = self.touch_until = 0.0
        self.strokes.reset()

    def chase(self, dt, work, edges, buttons):
        # Let the hand leave the tray before pursuing it. Extend the approach
        # for a distant target so a pounce doesn't land in the middle of nowhere.
        elapsed = self.time - self.started
        mx, my = self.cursor
        dx, dy = mx - self.x, my + 18 - self.y
        distance = math.hypot(dx, dy)
        l, top, r, b = work
        if self.hunt_manual and elapsed < 0.28:
            return
        if buttons or not (l <= mx <= r and top <= my <= b) or elapsed > 8:
            self.choose(edges)
            return
        if self.launch is None and (elapsed < 1.22 or distance > 158):
            approach = clamp((distance - 84) * 3.7, 0, 760 if self.hunt_manual else 400)
            approach *= ease(elapsed / 0.38)
            blend = 1 - math.exp(-8 * dt)
            self.vx += (dx / max(1, distance) * approach - self.vx) * blend
            self.vy += (dy / max(1, distance) * approach - self.vy) * blend
            self.x += self.vx * dt
            self.y += self.vy * dt
        else:
            if self.launch is None:
                reach = clamp(distance - 29, 0, 130) / max(1, distance)
                self.launch = self.time, self.x, self.y, dx * reach, dy * reach
            start, x, y, ux, uy = self.launch
            u = ease((self.time - start) / 0.69)
            # Arc away from the pointer, especially for a vertical approach.
            arc = math.sin(math.pi * u)
            self.x = (
                x
                + ux * u
                + (28 if x < (l + r) / 2 else -28)
                * arc
                * abs(uy)
                / max(1, math.hypot(ux, uy))
            )
            self.y = y + uy * u - 38 * arc * abs(ux) / max(1, math.hypot(ux, uy))
            self.vx = self.vy = 0
            if u >= 1:
                self.choose(edges)
                self.cooldown = self.time + 1
        self.x = clamp(self.x, l + RADIUS, r - RADIUS)
        self.y = clamp(self.y, top + HEIGHT, b)

    def grab(self):
        self.mind.cancel()
        self.mind.interact(self)
        self.recover(4 if self.sleeping else 2)
        self.strokes.reset()
        self.content_until = self.touch_until = 0
        self.wake_at = math.inf
        self.surf = self.heave = 0.0
        self.mode = "held"
        self.edge = None
        self.nap = self.thrown = False
        self.dizzy = self.surprise = self.bump = self.angry = 0.0
        self.vx = self.vy = 0.0

    def release(self, vx, vy):
        # Only a user fling arms the next impact. A shake has priority.
        shaken = self.dizzy > self.time
        if shaken:
            self.dizzy = self.time + 3.2
            vx, vy = vx * 0.35, vy * 0.35
        self.throw(vx, vy)
        self.recover(3)
        self.thrown = not shaken and math.hypot(vx, vy) >= 550
        if self.thrown:
            self.mind.fling(self, math.hypot(vx, vy))
        if self.thrown or shaken:
            self.remember(-0.24 if self.thrown else -0.12)
        elif math.hypot(vx, vy) < 95:
            self.remember(0.025)
            self.mind.grudge = max(0, self.mind.grudge - 8)

    def throw(self, vx, vy):
        self.mode = "fall"
        self.edge = None
        self.thrown = False
        self.vx, self.vy = vx, vy
        self.cooldown = self.time + 1.2

    def impact(self, speed):
        if self.thrown:
            if not self.mind.fake:
                self.angry = self.time + 2.65
            self.surprise = 0.0
            self.recover(4)
            self.thrown = False
        if speed > 210:
            self.bump = self.time + 0.28

    def startle(self):
        if self.mode in ("held", "fall", "carry") or self.time < max(
            self.cooldown, self.angry, self.dizzy
        ):
            return
        self.content_until = self.touch_until = 0.0
        self.nap = False
        self.throw(100 if self.cursor[0] < self.x else -100, -255)
        self.surprise = self.time + 0.85
        self.recover(4)
        self.cooldown = self.time + 4

    def rest(self):
        if not self.ready:
            return
        self.dizzy = self.surprise = self.bump = self.angry = 0.0
        self.thrown = False
        self.nap = True
        self.content_until = self.touch_until = 0.0
        if self.mode == "sit":
            self.land(self.edge)
        elif (
            self.edge and self.edge.contains(self.x) and 0 <= self.edge.y - self.y <= 60
        ):
            self.settle()
        else:
            self.throw(0, 0)

    def settle(self):
        self.mode = "settle"
        self.started = self.time
        self.gap = max(0, self.edge.y - self.y)
        self.vx = self.vy = 0.0

    def land(self, edge):
        self.edge = edge
        self.y = edge.y
        self.vy = 0
        self.mode = "sleep" if self.nap else "sit"
        self.until = self.time + random.uniform(6, 14)
        self.goal = self.x
        if self.nap:
            self.cooldown = self.time
            self.vx = 0
            if self.wake_at == math.inf:
                self.wake_at = self.time + random.uniform(20, 40)
                self.nap_after = self.wake_at + random.uniform(240, 420)
                self.next_dream = self.time + random.uniform(4, 9)
                self.dream_start = -10.0
        else:
            self.wake_at = math.inf
        self.nap = False
        if self.mind.fake and not self.sleeping:
            self.mind.begin(self, "flop")

    def play(self):
        if self.mode != "sit" or not self.ready:
            return
        self.recover(6)
        self.mode = "play"
        self.started = self.time
        self.play_after = self.time + random.uniform(40, 85)
        self.goal = clamp(
            self.x + (64 if self.cursor[0] > self.x else -64),
            self.edge.left,
            self.edge.right,
        )

    def choose(self, edges):
        # Prefer nearby, recently visited-by-cursor ledges without chasing each mouse move.
        mx, my = self.cursor

        def score(e):
            distance = math.hypot(clamp(self.x, e.left, e.right) - self.x, e.y - self.y)
            interest = math.hypot(clamp(mx, e.left, e.right) - mx, e.y - my)
            return (
                self.mind.preference(e)
                * (1 + 3 / (1 + interest / 150))
                / (1 + distance / 650)
            )

        options = edges[1:] or edges
        windows = [e for e in options if e.key.startswith("win:")]
        if windows and random.random() < 0.55:
            options = windows
        e = random.choices(options, weights=list(map(score, options)))[0]
        self.edge = e
        self.mode = "hover"
        self.until = self.time + random.uniform(7, 16)
        start = clamp(self.x, e.left, e.right)
        preference, spot = self.mind.favorite(e)
        if preference > 0 and random.random() < min(0.7, preference / 28):
            self.goal = clamp(spot + random.uniform(-36, 36), e.left, e.right)
        else:
            self.goal = random.uniform(
                max(start - 225, e.left), min(start + 225, e.right)
            )

    def follow_edge(self, dt, edges):
        old = self.edge
        matches = [e for e in edges if e.key == old.key]
        if not matches:
            if self.mode == "hover":
                self.choose(edges)
            else:
                self.drop()
            return
        e = min(matches, key=lambda a: abs(clamp(self.x, a.left, a.right) - self.x))
        if self.mode != "hover" and old.key.startswith("ui:") and abs(e.y - old.y) > 65:
            # A scrolled/recycled control cannot teleport a resting pet.
            self.drop()
            return
        self.edge = e
        shift = e.left - old.left if e.right - old.right == e.left - old.left else 0
        if self.mode != "hover":
            if e.contains(self.x) and e.right - e.left != old.right - old.left:
                fraction = (self.x - old.left) / max(1, old.right - old.left)
                shift = e.left + fraction * (e.right - e.left) - self.x
            if not e.contains(self.x + shift):
                self.drop()
                return
            if self.mode == "sit" and e.key.startswith("win:"):
                self.surf = clamp(self.surf + shift / 46, -1, 1)
                self.heave = clamp(self.heave + (e.y - old.y) / 32, -1, 1)
            self.x += shift
            self.y += e.y - old.y
        self.goal = clamp(self.goal + shift, e.left, e.right)

    def drop(self):
        self.mind.cancel()
        if self.sleeping or self.nap:
            self.surprise = self.time + 0.95
        self.nap = False
        self.wake_at = self.next_dream = math.inf
        self.dream_start = -10.0
        self.recover(4)
        self.throw(self.vx, max(0, self.vy))

    def step(
        self,
        dt,
        work,
        edges,
        cursor,
        clicked=False,
        buttons=False,
        windows=None,
        dragging=False,
        caret=None,
    ):
        self.time += dt
        now = self.time
        dx, dy = cursor[0] - self.x, cursor[1] - self.y + 18
        distance = math.hypot(dx, dy)
        previous_distance = math.hypot(
            self.cursor[0] - self.x, self.cursor[1] - self.y + 18
        )
        travel = math.dist(cursor, self.cursor)
        speed = travel / max(0.001, dt)
        move_x = cursor[0] - self.cursor[0]
        self.cursor = cursor
        if travel or clicked or buttons:
            self.mind.pointer_moved = now
        if travel > 2 or clicked or buttons:
            self.nap_after = max(self.nap_after, now + 25)
        self.surf *= math.exp(-6 * dt)
        self.heave *= math.exp(-8 * dt)
        if self.mode in ("held", "carry"):
            return
        self.mind.work = work
        if windows is not None:
            self.mind.observe(self, windows, dragging, caret, edges)
        if self.mind.advance(self, dt, edges, buttons or clicked):
            return
        if len(edges) > 1 and not self.had_ledges and self.mode == "hover":
            self.choose(edges)
        self.had_ledges = len(edges) > 1
        calm = self.mode in ("hover", "sit") and now >= max(
            self.angry, self.dizzy, self.surprise
        )
        on_head = (
            calm
            and self.mind.action in ("", "inspect", "wink")
            and not (buttons or clicked)
            and abs(dx) < 19
            and -21 < dy < 3
            and speed < 430
        )
        if self.strokes.sample(now, move_x, on_head):
            if now > self.content_until:
                self.remember(0.14)
                self.mind.cancel()
                self.mind.stroke(self)
            self.content_until = now + 1.75
            self.recover(1.5)
            self.until = max(self.until, now + 2.4)
        if on_head and travel:
            self.touch_until = now + 0.34
        touching = now < max(self.touch_until, self.content_until)
        if self.sleeping:
            if now >= self.wake_at:
                self.wake_at = math.inf
                self.nap = False
                self.cooldown = now + 4
                self.mode = "sit"
                self.until = now + random.uniform(8, 12)
                self.mind.begin(self, "stretch")
                self.recover(6)
            elif now >= self.next_dream:
                self.dream_start = now
                self.next_dream = now + random.uniform(10, 24)
        elif self.mode == "hunt":
            self.chase(dt, work, edges, buttons or clicked)
            return
        else:
            if speed > 25 and distance < 370:
                self.attention = now + 2
            if (
                self.ready
                and not touching
                and now > self.cooldown
                and (not buttons or clicked)
            ):
                if not (buttons or clicked) and self.mind.decide(
                    self, distance, travel, previous_distance
                ):
                    if self.mode == "flight":
                        return
                elif speed > 1550 and 52 < distance < 100:
                    self.startle()
                elif (
                    not buttons
                    and not clicked
                    and now > self.mind.grudge
                    and now > self.hunt_after
                    and 72 < distance < 680
                    and (12 < speed < 1700 or now < self.attention)
                    and (self.trust > -0.48 or now > self.hunt_after + 60)
                ):
                    self.hunt()
                    return
                elif (
                    now >= self.mind.grudge
                    and self.mode == "sit"
                    and self.edge.y - work[1] > HEIGHT + 22
                ):
                    if (
                        now > self.peek_after
                        and self.edge.key.startswith("win:")
                        and abs(self.surf) < 0.1
                        and distance > 52
                    ):
                        self.peek()
                        self.play_after = max(self.play_after, now + 12)
                    elif now > self.play_after or (clicked and 22 < distance < 175):
                        self.play()
                        self.cooldown = now + 9

        if self.edge:
            self.follow_edge(dt, edges)
        if self.mode == "peek":
            elapsed = now - self.started
            self.y = self.edge.y + peek_depth(elapsed)
            if elapsed >= 4.63:
                self.land(self.edge)
            return
        if self.mode == "sleep" and self.edge.y > work[3]:
            self.drop()
        if self.mode == "sit" and not touching and self.ready and now > self.until:
            self.mind.like(self, 2)
            if self.auto_naps and now >= self.nap_after:
                self.mind.begin(self, "yawn")
            else:
                self.choose(edges)
        if self.mode == "hover":
            if not self.edge:
                self.choose(edges)
            e = self.edge
            if (
                self.ready
                and now > self.until
                and not touching
                and abs(self.x - clamp(self.x, e.left, e.right)) < 1
                and 0 <= e.y - self.y < 32
            ):
                self.x = clamp(self.x, e.left, e.right)
                if random.random() < 0.72:
                    self.settle()
                else:
                    self.choose(edges)
            elif now > self.until + 6 and not touching:
                self.choose(edges)

        l, t, r, b = work
        ceiling = t + HEIGHT
        if self.mode == "settle":
            u = min(1, (now - self.started) / 0.74)
            self.y = self.edge.y - self.gap * (1 - u * u * (3 - 2 * u))
            if u >= 1:
                self.land(self.edge)
                self.bump = now + 0.14
        if self.mode == "play":
            # Three parabolic hops, with a brief pause on contact.
            phase = (now - self.started) / 0.48
            if phase >= 3:
                self.vx = 0
                self.land(self.edge)
            else:
                u = min(1, (phase % 1) / 0.86)
                height = max(0, min((31, 46, 23)[int(phase)], self.edge.y - ceiling))
                self.y = self.edge.y - height * 4 * u * (1 - u)
                self.vx = clamp((self.goal - self.x) * 2, -78, 78) if u < 1 else 0
                self.x = clamp(self.x + self.vx * dt, self.edge.left, self.edge.right)
                return

        count = max(1, math.ceil(dt * 120))
        h = dt / count
        for _ in range(count):
            if self.mode == "fall":
                self.ballistic(h, edges, l + RADIUS, ceiling, r - RADIUS)
            elif self.mode == "hover":
                e = self.edge
                look = (
                    clamp(dx * (0.18 + 0.48 * self.trust), -56, 56)
                    if self.attention > now
                    else 0
                )
                gx = clamp(
                    self.goal + look + 23 * math.sin(now * 0.63), e.left, e.right
                )
                gy = max(ceiling, e.y - 10 + 2.35 * math.sin(now * 1.65))
                if self.mind.action == "inspect" and self.mind.focus:
                    gx = clamp(self.mind.focus[0], e.left, e.right)
                if touching:
                    gx, gy = self.x, self.y
                blend = 1 - math.exp(-5 * h)
                self.vx += (clamp((gx - self.x) * 1.65, -200, 200) - self.vx) * blend
                self.vy += (clamp((gy - self.y) * 1.65, -200, 200) - self.vy) * blend
                self.x += self.vx * h
                self.y += self.vy * h
            elif self.mode == "sit":
                self.vx *= math.exp(-10 * h)
                self.x = clamp(self.x + self.vx * h, self.edge.left, self.edge.right)
            self.x = clamp(self.x, l + RADIUS, r - RADIUS)
            self.y = clamp(self.y, ceiling, b)

    def ballistic(self, h, edges, left, ceiling, right):
        x, y = self.x, self.y
        self.vx *= math.exp(-0.55 * h)
        self.vy = min(1650, self.vy + 1450 * h)
        self.x += self.vx * h
        self.y += self.vy * h
        if self.x < left or self.x > right:
            self.x = clamp(self.x, left, right)
            self.impact(abs(self.vx))
            self.vx *= -0.62
        if self.y < ceiling:
            self.y = ceiling
            self.impact(abs(self.vy))
            self.vy *= -0.48
        if self.y <= y:
            return
        # Sweep feet through one-way platforms and hit the first crossing.
        hit = min(
            (
                e
                for e in edges
                if y <= e.y <= self.y
                and e.contains(x + (self.x - x) * (e.y - y) / (self.y - y))
            ),
            key=lambda e: e.y,
            default=None,
        )
        if hit:
            self.impact(self.vy)
            self.y = hit.y
            self.vx *= 0.68
            if self.vy > 235 and not self.nap and hit.y - ceiling > 5:
                self.vy *= -0.34
            else:
                self.land(hit)
