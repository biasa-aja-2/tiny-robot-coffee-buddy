"""Tiny Robot Coffee Buddy -- make.fun art jam entry.

A cozy little robot buddy holding a cup of coffee, painted pixel by
pixel with nothing but the Python standard library. The program reads
no files, reaches no network, and always writes the same bytes: run
it twice and the two PNGs match exactly.

The picture is 1024x1024, a warm cafe scene: cream background with a
soft glow, a wooden table, and one tiny round robot front and centre,
big glossy eyes, a happy smile, rosy cheeks, a waving arm and the
other arm holding a terracotta mug of coffee with a heart in the
latte art and curls of steam rising off it.

The result lands in $MAKEFUN_OUTPUT_DIR as entry.png (or /output).
"""

import binascii
import math
import os
import struct
import zlib

W, H = 1024, 1024


def C(r, g, b):
    return (r, g, b)


# ---- palette ---------------------------------------------------------
BG_TOP = C(255, 233, 199)
BG_BOT = C(255, 214, 158)
GLOW = C(255, 247, 230)
TABLE_TOP = C(201, 138, 90)
TABLE_BOT = C(169, 107, 63)
TABLE_LINE = C(143, 90, 51)
TABLE_HI = C(232, 176, 126)
OUTLINE = C(176, 106, 59)        # warm terracotta-brown outlines
BODY = C(255, 246, 232)          # robot cream
BODY_SHADE = C(240, 200, 150)
TEAL = C(63, 167, 160)
TEAL_DARK = C(38, 120, 115)
TEAL_LIGHT = C(214, 238, 233)
CUP = C(217, 108, 74)
CUP_DARK = C(190, 84, 52)
CUP_BAND = C(255, 243, 214)
COFFEE = C(107, 63, 42)
LATTE = C(255, 243, 214)
EYE = C(58, 46, 42)
MOUTH = C(90, 52, 40)
CHEEK = C(255, 158, 142)
HEART = C(255, 107, 107)
BULB = C(255, 179, 71)
GOLD = C(245, 183, 76)
BEAN = C(122, 74, 44)
SHADOW = C(90, 52, 30)
WHITE = C(255, 255, 255)


def _lerp(a, b, t):
    return int(a + (b - a) * t + 0.5)


def _mix(c1, c2, t):
    return (_lerp(c1[0], c2[0], t), _lerp(c1[1], c2[1], t),
            _lerp(c1[2], c2[2], t))


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def px(self, x, y, col, a=1.0):
        """Blend one pixel. a=1 replaces, a=0 leaves it alone."""
        if x < 0 or x >= self.w or y < 0 or y >= self.h or a <= 0.0:
            return
        row = self.rows[y]
        i = x * 3
        if a >= 1.0:
            row[i] = col[0]
            row[i + 1] = col[1]
            row[i + 2] = col[2]
            return
        ia = 1.0 - a
        row[i] = int(row[i] * ia + col[0] * a + 0.5)
        row[i + 1] = int(row[i + 1] * ia + col[1] * a + 0.5)
        row[i + 2] = int(row[i + 2] * ia + col[2] * a + 0.5)

    def span(self, y, x0f, x1f, col, a=1.0):
        """Fill row y from float x0f to x1f (pixel coverage [x, x+1))."""
        if y < 0 or y >= self.h or x1f <= 0 or x0f >= self.w or a <= 0.0:
            return
        x0f = max(x0f, 0.0)
        x1f = min(x1f, float(self.w))
        if x1f <= x0f:
            return
        row = self.rows[y]
        lo = int(math.floor(x0f))
        hi = int(math.ceil(x1f)) - 1
        if a >= 1.0:
            # solid interior run, blended edge pixels
            solid0 = int(math.ceil(x0f - 0.5 + 1e-9)) if False else None
            first_full = int(math.ceil(x0f))
            last_full = int(math.floor(x1f)) - 1
            # edge pixel at lo
            if lo < first_full:
                cov = min(lo + 1.0, x1f) - max(float(lo), x0f)
                if cov > 0.0:
                    self.px(lo, y, col, cov)
            if last_full >= first_full:
                n = last_full - first_full + 1
                row[first_full * 3:(last_full + 1) * 3] = bytes(col) * n
            if hi > last_full:
                cov = min(hi + 1.0, x1f) - max(float(hi), x0f)
                if cov > 0.0:
                    self.px(hi, y, col, cov)
            return
        for x in range(lo, hi + 1):
            cov = min(x + 1.0, x1f) - max(float(x), x0f)
            if cov > 0.0:
                self.px(x, y, col, a * cov)

    def circle(self, cx, cy, r, col, a=1.0):
        if r <= 0:
            return
        y0 = int(math.floor(cy - r))
        y1 = int(math.ceil(cy + r))
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            dy = (y + 0.5) - cy
            if abs(dy) >= r:
                continue
            half = math.sqrt(r * r - dy * dy)
            self.span(y, cx - half, cx + half, col, a)

    def ellipse(self, cx, cy, rx, ry, col, a=1.0):
        if rx <= 0 or ry <= 0:
            return
        y0 = int(math.floor(cy - ry))
        y1 = int(math.ceil(cy + ry))
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            dy = (y + 0.5) - cy
            if abs(dy) >= ry:
                continue
            half = rx * math.sqrt(1.0 - (dy * dy) / (ry * ry))
            self.span(y, cx - half, cx + half, col, a)

    def rrect(self, x, y, w, h, rad, col, a=1.0):
        """Filled rounded rectangle, top-left (x, y), size w x h."""
        rad = min(rad, w / 2.0, h / 2.0)
        y0 = int(math.floor(y))
        y1 = int(math.ceil(y + h))
        for yy in range(max(0, y0), min(self.h, y1 + 1)):
            yc = yy + 0.5
            if yc < y + rad:
                dy = yc - (y + rad)
                half = math.sqrt(max(0.0, rad * rad - dy * dy))
                self.span(yy, x + rad - half, x + w - rad + half, col, a)
            elif yc > y + h - rad:
                dy = yc - (y + h - rad)
                half = math.sqrt(max(0.0, rad * rad - dy * dy))
                self.span(yy, x + rad - half, x + w - rad + half, col, a)
            else:
                self.span(yy, float(x), float(x + w), col, a)

    def poly(self, pts, col, a=1.0):
        """Even-odd scanline polygon fill from [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = int(math.floor(min(ys)))
        y1 = int(math.ceil(max(ys)))
        n = len(pts)
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                self.span(y, xs[j], xs[j + 1], col, a)

    def disc_line(self, pts, width, col, a=1.0):
        """Thick polyline drawn as stamped discs (round caps/joins)."""
        r = width / 2.0
        step = max(1.0, width / 4.0)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            n = max(1, int(dist / step))
            for k in range(n + 1):
                t = k / n
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                            r, col, a)

    def outlined_line(self, pts, width, col, outline, ow=5.0):
        self.disc_line(pts, width + 2 * ow, outline)
        self.disc_line(pts, width, col)

    def heart(self, cx, cy, s, col, a=1.0):
        """Heart centred at (cx, cy), roughly s wide, s tall."""
        self.circle(cx - 0.42 * s, cy - 0.28 * s, 0.52 * s, col, a)
        self.circle(cx + 0.42 * s, cy - 0.28 * s, 0.52 * s, col, a)
        self.poly([(cx - 0.92 * s, cy - 0.05 * s),
                   (cx + 0.92 * s, cy - 0.05 * s),
                   (cx, cy + 0.98 * s)], col, a)

    def sparkle(self, cx, cy, r, col, a=1.0):
        k = 0.22
        self.poly([(cx, cy - r), (cx + k * r, cy - k * r),
                   (cx + r, cy), (cx + k * r, cy + k * r),
                   (cx, cy + r), (cx - k * r, cy + k * r),
                   (cx - r, cy), (cx - k * r, cy - k * r)], col, a)


def _qbez(p0, p1, p2, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


def _chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF)


def save_png(cv, path):
    raw = bytearray()
    for row in cv.rows:
        raw.append(0)
        raw += row
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---- scene -----------------------------------------------------------

def draw_background(cv):
    # warm vertical gradient, row by row
    for y in range(H):
        t = y / (H - 1)
        col = _mix(BG_TOP, BG_BOT, t)
        cv.rows[y][:] = bytes(col) * W
    # soft glow behind the robot
    cv.circle(512, 500, 400, GLOW, 0.45)
    cv.circle(512, 500, 330, GLOW, 0.35)
    # gentle bokeh dots
    for (x, y, r, a) in [(150, 180, 34, 0.35), (880, 150, 26, 0.30),
                         (920, 420, 40, 0.22), (90, 480, 30, 0.25),
                         (250, 90, 20, 0.30), (760, 90, 16, 0.30),
                         (120, 700, 22, 0.20), (900, 700, 26, 0.20)]:
        cv.circle(x, y, r, WHITE, a)


def draw_table(cv):
    # wooden table from y=800 down, with a highlight edge and planks
    for y in range(800, H):
        t = (y - 800) / (H - 800)
        col = _mix(TABLE_TOP, TABLE_BOT, t)
        cv.rows[y][:] = bytes(col) * W
    cv.rows[800][:] = bytes(TABLE_HI) * W
    cv.rows[801][:] = bytes(TABLE_HI) * W
    for y in (872, 944):
        for x in range(W):
            cv.px(x, y, TABLE_LINE, 0.55)
            cv.px(x, y + 1, TABLE_LINE, 0.25)
    # soft shadow where the robot sits
    cv.ellipse(512, 824, 258, 34, SHADOW, 0.16)


def draw_robot_back(cv):
    # antenna (behind the head): stem, glowing bulb, little heart
    cv.disc_line([(512, 308), (512, 224)], 10, TEAL_DARK)
    cv.circle(512, 208, 30, BULB, 0.30)
    cv.circle(512, 208, 24, BULB)
    cv.circle(504, 200, 7, WHITE, 0.85)
    cv.heart(512, 150, 30, HEART)
    # ears
    for cx in (362, 662):
        cv.circle(cx, 420, 34, OUTLINE)
        cv.circle(cx, 420, 27, TEAL)
        cv.circle(cx - 7, 413, 8, WHITE, 0.7)
    # waving left arm (behind the body so the root tucks in)
    cv.outlined_line([(404, 606), (330, 528), (306, 470)], 30, BODY,
                     OUTLINE, 6.0)


def draw_robot_body(cv):
    # head: big rounded square; body: rounded rect below it
    cv.rrect(366, 296, 292, 252, 92, OUTLINE)
    cv.rrect(374, 304, 276, 236, 84, BODY)
    cv.rrect(398, 536, 228, 238, 62, OUTLINE)
    cv.rrect(406, 544, 212, 222, 54, BODY)
    # gentle shading low on the head and body
    cv.ellipse(512, 540, 128, 42, BODY_SHADE, 0.30)
    cv.ellipse(512, 762, 100, 30, BODY_SHADE, 0.30)
    # feet
    for cx in (452, 572):
        cv.ellipse(cx, 782, 48, 24, OUTLINE)
        cv.ellipse(cx, 780, 41, 19, TEAL)
        cv.ellipse(cx - 12, 774, 12, 6, WHITE, 0.5)


def draw_face(cv):
    # happy eyebrows
    cv.disc_line(_qbez((418, 386), (452, 366), (486, 386)), 9, OUTLINE)
    cv.disc_line(_qbez((538, 386), (572, 366), (606, 386)), 9, OUTLINE)
    # big glossy eyes
    for cx in (452, 572):
        cv.circle(cx, 432, 36, EYE)
        cv.circle(cx - 11, 420, 11, WHITE)
        cv.circle(cx + 12, 444, 6, WHITE, 0.9)
    # rosy cheeks
    cv.ellipse(414, 502, 27, 16, CHEEK, 0.75)
    cv.ellipse(610, 502, 27, 16, CHEEK, 0.75)
    # open happy smile: a crescent of two arcs
    outer = _qbez((458, 488), (512, 556), (566, 488), 28)
    inner = _qbez((566, 488), (512, 522), (458, 488), 28)
    cv.poly(outer + inner, MOUTH)
    # tiny tongue peeking at the bottom of the smile
    cv.ellipse(512, 512, 18, 8, C(255, 130, 130), 0.9)
    # chest panel with a heart and two buttons
    cv.rrect(448, 606, 128, 116, 26, OUTLINE)
    cv.rrect(454, 612, 116, 104, 21, TEAL_LIGHT)
    cv.heart(512, 652, 34, HEART)
    cv.circle(478, 694, 7, TEAL_DARK)
    cv.circle(512, 694, 7, TEAL_DARK)
    cv.circle(546, 694, 7, TEAL_DARK)


def draw_front(cv):
    # waving hand at the end of the left arm: a mitten with two
    # finger bumps on top and a thumb on the outer side
    cv.circle(300, 458, 34, OUTLINE)
    cv.circle(300, 458, 27, BODY)
    cv.circle(284, 430, 11, BODY)
    cv.circle(308, 424, 11, BODY)
    cv.circle(328, 450, 10, BODY)
    # right arm reaching out to the mug
    cv.outlined_line([(620, 626), (664, 656)], 30, BODY, OUTLINE, 6.0)
    cv.circle(676, 662, 26, OUTLINE)
    cv.circle(676, 662, 20, BODY)


def draw_mug(cv):
    # terracotta mug, held up at the robot's right
    cv.rrect(628, 592, 168, 158, 26, OUTLINE)
    cv.rrect(636, 600, 152, 142, 20, CUP)
    # cream band with a little heart
    for y in range(660, 698):
        cv.span(y, 636.0, 788.0, CUP_BAND)
    for y in (660, 697):
        for x in range(636, 788):
            cv.px(x, y, CUP_DARK, 0.6)
    cv.heart(712, 676, 22, HEART)
    # handle: a thick arc on the mug's right side
    arc = []
    for i in range(25):
        t = -1.15 + (2.30 * i / 24)
        arc.append((788 + 44 * math.cos(t), 672 + 44 * math.sin(t)))
    cv.disc_line(arc, 20, CUP_DARK)
    cv.disc_line(arc, 12, CUP)
    # coffee surface with a heart of latte art
    cv.ellipse(712, 606, 70, 16, COFFEE)
    cv.heart(712, 604, 20, LATTE)
    # steam: two lazy curls rising off the coffee
    cv.disc_line(_qbez((684, 588), (668, 540), (688, 496), 20)
                 + _qbez((688, 496), (706, 458), (690, 428), 20),
                 8, WHITE, 0.85)
    cv.disc_line(_qbez((740, 588), (758, 544), (738, 500), 20)
                 + _qbez((738, 500), (722, 464), (740, 436), 20),
                 8, WHITE, 0.85)
    cv.heart(712, 408, 20, HEART, 0.9)


def draw_details(cv):
    # floating hearts and sparkles around the buddy
    cv.heart(262, 330, 26, HEART, 0.95)
    cv.heart(800, 296, 20, HEART, 0.9)
    cv.heart(848, 560, 18, HEART, 0.85)
    cv.heart(180, 620, 16, HEART, 0.85)
    cv.sparkle(330, 210, 22, GOLD)
    cv.sparkle(706, 216, 18, GOLD)
    cv.sparkle(868, 380, 16, GOLD)
    cv.sparkle(158, 420, 14, GOLD)
    cv.sparkle(622, 300, 12, WHITE, 0.8)
    # coffee beans resting on the table
    for (bx, by) in [(296, 906), (748, 922), (668, 884)]:
        cv.ellipse(bx, by, 27, 18, BEAN)
        cv.disc_line(_qbez((bx - 16, by - 8), (bx, by), (bx + 16, by + 8)),
                     5, C(232, 196, 160))


def main():
    cv = Canvas(W, H)
    draw_background(cv)
    draw_table(cv)
    draw_robot_back(cv)
    draw_robot_body(cv)
    draw_face(cv)
    draw_front(cv)
    draw_mug(cv)
    draw_details(cv)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "entry.png")
        n = save_png(cv, path)
    except OSError:
        path = "entry.png"
        n = save_png(cv, path)
    print("wrote %s (%d bytes, %dx%d)" % (path, n, W, H))


if __name__ == "__main__":
    main()
