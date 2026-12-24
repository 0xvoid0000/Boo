"""Small gestures and time-based animation curves for the desktop companion."""

import math


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def peek_depth(t):
    # Slip behind the edge, look out twice, then float back onto it.
    return (
        29 * ease(t / 0.66)
        - 10 * ease((t - 0.96) / 0.46)
        + 9 * ease((t - 1.98) / 0.37)
        - 12 * ease((t - 2.62) / 0.57)
        - 16 * ease((t - 3.85) / 0.78)
    )


class Strokes:
    """Recognize back-and-forth movement over the crown, ignoring jitter."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.last = -10.0
        self.run = 0.0
        self.direction = 0
        self.turns = 0
        self.started = None

    def sample(self, now, move, over_head):
        if not over_head or now - self.last > 0.38:
            self.reset()
        if not over_head or not move:
            return False
        if self.started is None:
            self.started = now
        self.last = now
        if move * self.direction < 0 and abs(self.run) >= 7:
            self.turns += 1
            self.run = 0.0
        if not self.run:
            self.direction = math.copysign(1, move)
        self.run += move
        if self.turns >= 2 and abs(self.run) >= 5 and now - self.started >= 0.18:
            self.reset()
            return True
        return False
