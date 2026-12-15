"""Where a translation goes. Pure geometry (physical pixels) -> fully unit-testable."""
from __future__ import annotations

Rect = tuple[int, int, int, int]       # left, top, width, height


def max_text_width(mode: str, region: Rect, bounds: Rect, frac: float) -> int:
    if mode == "fixed_bottom":
        return int(bounds[2] * frac)
    # follow the region width, but never become a narrow column (tiny regions around one word)
    return int(min(bounds[2] * 0.95, max(region[2] * frac, bounds[2] * 0.35)))


HORIZONTAL = ("region", "screen_center", "screen_left", "screen_right")


def compute_placement(mode: str, region: Rect, size: tuple[int, int], bounds: Rect, gap: int = 6,
                      horizontal: str = "region", offset: tuple[float, float] = (0.0, 0.0)) -> tuple[int, int]:
    """Top-left of the subtitle window, clamped inside ``bounds`` (the monitor).

    ``horizontal`` overrides the left/right placement relative to the monitor; ``offset`` then moves the box by that
    percentage of the monitor's width / height (the user's own correction)."""
    rl, rt, rw, rh = region
    w, h = size
    bl, bt, bw, bh = bounds
    if mode == "below":
        x, y = rl + (rw - w) // 2, rt + rh + gap
        if y + h > bt + bh:                                  # no room below: flip above
            y = rt - h - gap
    elif mode == "above":
        x, y = rl + (rw - w) // 2, rt - h - gap
        if y < bt:
            y = rt + rh + gap
    elif mode == "fixed_bottom":
        x, y = bl + (bw - w) // 2, bt + bh - h - int(bh * 0.05)
    else:                                                    # cover: centred on the original text
        x, y = rl + (rw - w) // 2, rt + (rh - h) // 2
    if horizontal == "screen_center":
        x = bl + (bw - w) // 2
    elif horizontal == "screen_left":
        x = bl + int(bw * 0.02)
    elif horizontal == "screen_right":
        x = bl + bw - w - int(bw * 0.02)
    x += int(bw * offset[0] / 100)
    y += int(bh * offset[1] / 100)
    x = max(bl, min(x, bl + bw - w))
    y = max(bt, min(y, bt + bh - h))
    return int(x), int(y)


def to_logical(rect: Rect, monitor: Rect, screen: Rect) -> Rect:
    """Physical pixels -> Qt's logical desktop coordinates, using the geometry of the screen that shows ``monitor``.

    Dividing by the scale factor is only right for the screen at (0, 0): on a scaled second monitor it moves the
    window sideways (towards, or past, that monitor's left edge)."""
    x, y, w, h = rect
    ml, mt, mw, mh = monitor
    sl, st, sw, sh = screen
    fx, fy = sw / max(1, mw), sh / max(1, mh)
    return sl + round((x - ml) * fx), st + round((y - mt) * fy), max(1, round(w * fx)), max(1, round(h * fy))


def overlaps(a: Rect, b: Rect) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def avoid_regions(x: int, y: int, size: tuple[int, int], region: Rect, blocked: list[Rect], bounds: Rect,
                  gap: int = 6) -> tuple[int, int] | None:
    """For captures that see our own window: the nearest spot to (x, y) that covers no captured region.
    None if the monitor has no such spot."""
    w, h = size
    bl, bt, bw, bh = bounds
    xs = max(bl, min(x, bl + bw - w))

    def free(px, py):
        return (bl <= px and px + w <= bl + bw and bt <= py and py + h <= bt + bh
                and not any(overlaps((px, py, w, h), r) for r in blocked))

    if free(x, y):
        return x, y
    cands = [(xs, region[1] + region[3] + gap), (xs, region[1] - h - gap)]
    for rl, rt, rw, rh in blocked:
        cands += [(xs, rt + rh + gap), (xs, rt - h - gap), (rl + rw + gap, y), (rl - w - gap, y)]
    ok = [c for c in cands if free(*c)]
    if not ok:
        return None
    return min(ok, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)
