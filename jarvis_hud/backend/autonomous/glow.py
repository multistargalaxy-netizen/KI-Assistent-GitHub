"""Soft animated glow border (ice cyan <-> liquid gold) rendered as premultiplied BGRA strips.

Style follows the Claude computer-use indicator: a wide, very soft light that hugs a rounded
rectangle, a thin luminous rim and a slow colour flow around the perimeter. The frame is drawn
as four strips (top, bottom, left, right) so the inside of the target stays fully clickable.
"""

import math

import numpy as np

GLOW = 44          # glow width outside the frame in physical pixels
INSET = 10         # how far the inner glow reaches into the frame
RADIUS = 14        # corner radius of the light frame
CYAN = np.array([40, 225, 255], dtype=np.float32)    # RGB ice cyan
GOLD = np.array([240, 176, 70], dtype=np.float32)    # RGB liquid gold


def strips(left, top, right, bottom, glow=GLOW, inset=INSET):
    """Return (x, y, width, height) of the four strips: top, bottom, left, right."""
    outer_left, outer_top = left - glow, top - glow
    outer_width = right - left + 2 * glow
    band = glow + inset
    inner_height = bottom - top - 2 * inset
    return (
        (outer_left, outer_top, outer_width, band),
        (outer_left, bottom - inset, outer_width, band),
        (outer_left, top + inset, band, max(1, inner_height)),
        (right - inset, top + inset, band, max(1, inner_height)),
    )


def screen_strips(left, top, right, bottom, glow=GLOW):
    """Four strips inside a monitor edge for the full-screen variant (light shines inwards)."""
    width, height = right - left, bottom - top
    return (
        (left, top, width, glow),
        (left, bottom - glow, width, glow),
        (left, top + glow, glow, max(1, height - 2 * glow)),
        (right - glow, top + glow, glow, max(1, height - 2 * glow)),
    )


def signed_distance(xs, ys, frame, radius):
    """Signed distance to a rounded rectangle (negative inside)."""
    left, top, right, bottom = frame
    cx, cy = (left + right) / 2, (top + bottom) / 2
    hx, hy = (right - left) / 2 - radius, (bottom - top) / 2 - radius
    qx = np.abs(xs - cx) - hx
    qy = np.abs(ys - cy) - hy
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
    inside = np.minimum(np.maximum(qx, qy), 0)
    return outside + inside - radius


_CACHE = {}


def _geometry(rect, frame, glow, inset, radius, inward):
    key = (rect, frame, glow, inset, radius, inward)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    if len(_CACHE) > 16:
        _CACHE.clear()
    x, y, width, height = rect
    xs = np.arange(x, x + width, dtype=np.float32)[None, :] + .5
    ys = np.arange(y, y + height, dtype=np.float32)[:, None] + .5
    d = signed_distance(xs, ys, frame, radius)
    if inward:  # monitor frame: the light sits on the screen edge and blooms into the screen
        d = -d - 2
    rim = np.exp(-(d / 1.35) ** 2)
    outer = np.clip(d, 0, None) / (glow * .42)
    halo = np.exp(-outer ** 1.6) * (d > -1)
    bloom = np.exp(np.clip(d, None, 0) / (inset * .35)) * (d <= 0)
    fade = np.clip((glow - d) / 6, 0, 1)
    cx, cy = (frame[0] + frame[2]) / 2, (frame[1] + frame[3]) / 2
    angle = np.broadcast_to((np.arctan2(ys - cy, xs - cx) / (2 * math.pi)) % 1.0, d.shape).astype(np.float32)
    white = (rim * .45)[..., None]
    cached = (rim * .85 * fade, halo * .62 * fade, bloom * .30 * fade, angle, white)
    _CACHE[key] = cached
    return cached


def render(rect, frame, phase, pulse, glow=GLOW, inset=INSET, radius=RADIUS, inward=False):
    """Premultiplied BGRA uint8 image for one strip.

    rect   -- (x, y, width, height) of the strip in screen pixels
    frame  -- (left, top, right, bottom) the light hugs (window or monitor)
    phase  -- animation time in seconds (moves the colour flow)
    pulse  -- 0..1 breathing intensity
    inward -- True for the full-screen variant (glow inside the monitor edge)
    """
    rect, frame = tuple(int(v) for v in rect), tuple(int(v) for v in frame)
    rim, halo, bloom, angle, white = _geometry(rect, frame, glow, inset, radius, inward)
    alpha = np.clip(rim + halo * (.55 + .25 * pulse) + bloom, 0, 1)
    # Colour flows slowly around the frame: two soft cyan/gold lobes travelling clockwise.
    wave = .5 + .5 * np.sin(2 * math.pi * (angle * 2 - phase * .12))
    mix = (wave * wave * (3 - 2 * wave))[..., None]   # smoothstep
    colour = GOLD * (1 - mix) + CYAN * mix
    colour += (255 - colour) * white                  # white-hot core on the rim
    premultiplied = colour * alpha[..., None]
    height, width = alpha.shape
    out = np.empty((height, width, 4), dtype=np.uint8)
    out[..., 0] = premultiplied[..., 2]
    out[..., 1] = premultiplied[..., 1]
    out[..., 2] = premultiplied[..., 0]
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return out
