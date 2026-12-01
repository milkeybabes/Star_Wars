"""Pure layout calculations shared by display and input."""

BEZEL_SIZE = (2048, 1152)
# The transparent opening reaches x=260..1786 at its widest.
# A 1528x1146 4:3 raster covers the opening; the PNG masks its rounded edges.
BEZEL_VIEW = (259, 3, 1528, 1146)


def fit(size, aspect):
    w, h = (max(1, int(v)) for v in size)
    aw, ah = aspect
    if w * ah > h * aw:
        fw, fh = max(1, h * aw // ah), h
    else:
        fw, fh = w, max(1, w * ah // aw)
    return ((w - fw) // 2, (h - fh) // 2, fw, fh)


def layout(size, bezel=False):
    """Return (game rectangle, artwork rectangle or None), in display pixels."""
    if not bezel:
        return fit(size, (4, 3)), None
    ax, ay, aw, ah = fit(size, BEZEL_SIZE)
    x, y, w, h = BEZEL_VIEW
    x0 = ax + round(x * aw / BEZEL_SIZE[0])
    y0 = ay + round(y * ah / BEZEL_SIZE[1])
    x1 = ax + round((x + w) * aw / BEZEL_SIZE[0])
    y1 = ay + round((y + h) * ah / BEZEL_SIZE[1])
    return (x0, y0, max(1, x1 - x0), max(1, y1 - y0)), (ax, ay, aw, ah)


def from_pixel(rect, px, py):
    x, y, w, h = rect
    return (px - x) * 1024 / w - 512, 576 - (py - y) * 1152 / h
