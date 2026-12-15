#!/usr/bin/env python3
"""Deny Everything: a golden retriever enthroned in exploded cushion fluff.

Pure stdlib. Draws one 1024x1024 editorial cartoon to /output/entry.png
(or $OUTPUT_DIR/entry.png). Own rasterizer + PNG encoder, supersampled 2x.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliasing

INK = (58, 36, 21)        # warm dark brown outline
WALL = (247, 227, 184)    # warm cream
WALL_D = (238, 210, 155)
FLOOR = (190, 116, 66)
FLOOR_D = (168, 98, 52)
TEAL = (23, 97, 107)      # sofa
TEAL_D = (16, 74, 84)
TEAL_L = (35, 124, 133)
CORAL = (228, 87, 61)     # cushion cover / cape
CORAL_D = (196, 64, 42)
GOLD = (238, 168, 62)     # retriever coat
GOLD_D = (201, 127, 46)   # ears / shading
GOLD_L = (250, 199, 106)
CREAM = (251, 227, 176)   # muzzle / chest
FLUFF = (255, 253, 245)
FLUFF_S = (214, 226, 232)  # fluff shadow
RED = (198, 58, 50)
PINK = (244, 150, 140)
WHITE = (255, 255, 255)
BLACK = (40, 26, 18)


class Canvas:
    def __init__(self, w, h, ss, bg):
        self.w, self.h, self.ss = w, h, ss
        self.W, self.H = w * ss, h * ss
        self.buf = bytearray(bytes(bg) * (self.W * self.H))

    def _span(self, x0, x1, y, col):
        if y < 0 or y >= self.H:
            return
        x0 = max(0, x0)
        x1 = min(self.W - 1, x1)
        if x1 < x0:
            return
        i = (y * self.W + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(int(x * s), int((x + w) * s) - 1, yy, col)

    def ellipse(self, cx, cy, rx, ry, col):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(int(cx - dx), int(cx + dx), y, col)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col):
        s = self.ss
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
        exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        x0, x1 = int((cx - ext) * s), int((cx + ext) * s)
        y0, y1 = int((cy - exty) * s), int((cy + exty) * s)
        buf, Wd = self.buf, self.W
        cr, cg, cb = col
        for y in range(max(0, y0), min(self.H - 1, y1) + 1):
            dy = y / s - cy
            row = y * Wd * 3
            run = None
            for x in range(max(0, x0), min(Wd - 1, x1) + 1):
                dx = x / s - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                inside = u * u + v * v <= 1.0
                if inside and run is None:
                    run = x
                elif not inside and run is not None:
                    i = row + run * 3
                    buf[i:i + (x - run) * 3] = bytes(col) * (x - run)
                    run = None
            if run is not None:
                i = row + run * 3
                buf[i:i + (min(Wd - 1, x1) + 1 - run) * 3] = \
                    bytes(col) * (min(Wd - 1, x1) + 1 - run)

    def poly(self, pts, col):
        s = self.ss
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * s), int(max(ys) * s)
        n = len(pts)
        for y in range(y0, y1 + 1):
            fy = y / s
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= fy < yy2) or (yy2 <= fy < yy1):
                    xs.append(x1 + (fy - yy1) / (yy2 - yy1) * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(int(xs[i] * s), int(xs[i + 1] * s), y, col)

    def line(self, x1, y1, x2, y2, w, col):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / 3))
        r = w / 2
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, col)

    def polyline(self, pts, w, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)

    def arc(self, cx, cy, r, a0, a1, w, col):
        steps = max(4, int(abs(a1 - a0) * r / 3))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], w, col)
            prev = p

    # --- outlined shapes (editorial line) ---
    def ellipse_o(self, cx, cy, rx, ry, col, lw=7, outline=INK):
        self.ellipse(cx, cy, rx + lw / 2, ry + lw / 2, outline)
        self.ellipse(cx, cy, rx - lw / 2, ry - lw / 2, col)

    def rot_ellipse_o(self, cx, cy, rx, ry, deg, col, lw=7, outline=INK):
        self.rot_ellipse(cx, cy, rx + lw / 2, ry + lw / 2, deg, outline)
        self.rot_ellipse(cx, cy, rx - lw / 2, ry - lw / 2, deg, col)

    def poly_o(self, pts, col, lw=7, outline=INK):
        self.poly(pts, col)
        self.polyline(pts + [pts[0]], lw, outline)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, col)

    def rrect_o(self, x, y, w, h, r, col, lw=7, outline=INK):
        self.rrect(x - lw / 2, y - lw / 2, w + lw, h + lw, r + lw / 2, outline)
        self.rrect(x + lw / 2, y + lw / 2, w - lw, h - lw, max(2, r - lw / 2), col)

    def blob(self, circles, col=FLUFF, lw=6, outline=INK):
        """Union of circles with one clean outline (fluff, clouds)."""
        for cx, cy, r in circles:
            self.ellipse(cx, cy, r + lw / 2, r + lw / 2, outline)
        for cx, cy, r in circles:
            self.ellipse(cx, cy, r - lw / 2, r - lw / 2, col)


# Stroke font: polylines in a unit box, y down.
FONT = {
    'A': [[(0, 1), (.5, 0), (1, 1)], [(.24, .64), (.76, .64)]],
    'B': [[(0, 0), (0, 1)], [(0, 0), (.6, 0), (.85, .16), (.85, .34), (.6, .5), (0, .5)],
          [(.6, .5), (.9, .66), (.9, .84), (.6, 1), (0, 1)]],
    'C': [[(.92, .22), (.68, .04), (.34, .04), (.08, .28), (.08, .72), (.34, .96), (.68, .96), (.92, .78)]],
    'D': [[(0, 0), (0, 1)], [(0, 0), (.55, 0), (.92, .3), (.92, .7), (.55, 1), (0, 1)]],
    'E': [[(.9, 0), (0, 0), (0, 1), (.9, 1)], [(0, .5), (.72, .5)]],
    'F': [[(.9, 0), (0, 0), (0, 1)], [(0, .5), (.7, .5)]],
    'G': [[(.92, .24), (.66, .04), (.32, .04), (.08, .3), (.08, .72), (.34, .96), (.72, .96), (.92, .78), (.92, .56), (.58, .56)]],
    'H': [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]],
    'I': [[(.5, 0), (.5, 1)], [(.18, 0), (.82, 0)], [(.18, 1), (.82, 1)]],
    'J': [[(.85, 0), (.85, .74), (.62, .97), (.3, .97), (.1, .78)]],
    'K': [[(0, 0), (0, 1)], [(.92, 0), (.08, .52)], [(.34, .38), (.95, 1)]],
    'L': [[(0, 0), (0, 1), (.9, 1)]],
    'M': [[(0, 1), (0, 0), (.5, .55), (1, 0), (1, 1)]],
    'N': [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    'O': [[(.5, 0), (.85, .1), (.97, .5), (.85, .9), (.5, 1), (.15, .9), (.03, .5), (.15, .1), (.5, 0)]],
    'P': [[(0, 1), (0, 0), (.62, 0), (.9, .18), (.9, .4), (.62, .56), (0, .56)]],
    'Q': [[(.5, 0), (.85, .1), (.97, .5), (.85, .9), (.5, 1), (.15, .9), (.03, .5), (.15, .1), (.5, 0)],
          [(.62, .74), (1, 1.02)]],
    'R': [[(0, 1), (0, 0), (.62, 0), (.9, .18), (.9, .4), (.62, .56), (0, .56)],
          [(.55, .56), (.95, 1)]],
    'S': [[(.9, .2), (.64, .03), (.3, .05), (.1, .26), (.16, .44), (.5, .54), (.84, .62), (.9, .8), (.66, .97), (.3, .96), (.08, .8)]],
    'T': [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]],
    'U': [[(.05, 0), (.05, .7), (.28, .97), (.72, .97), (.95, .7), (.95, 0)]],
    'V': [[(0, 0), (.5, 1), (1, 0)]],
    'W': [[(0, 0), (.22, 1), (.5, .34), (.78, 1), (1, 0)]],
    'X': [[(0, 0), (1, 1)], [(1, 0), (0, 1)]],
    'Y': [[(0, 0), (.5, .46), (1, 0)], [(.5, .46), (.5, 1)]],
    'Z': [[(.05, 0), (.95, 0), (.05, 1), (.95, 1)]],
    '.': [[(.5, .96), (.5, 1.0)]],
    '!': [[(.5, 0), (.5, .68)], [(.5, .94), (.5, 1.0)]],
    "'": [[(.5, 0), (.42, .2)]],
    '?': [[(.14, .2), (.36, .03), (.68, .05), (.86, .26), (.72, .46), (.5, .56), (.5, .72)],
          [(.5, .94), (.5, 1.0)]],
    '-': [[(.12, .52), (.88, .52)]],
    ',': [[(.52, .88), (.4, 1.04)]],
    ' ': [],
}


def draw_text(c, s, cx, top, size, col, w=9):
    adv = size * 0.72
    total = adv * len(s) - size * 0.2
    x = cx - total / 2
    for ch in s:
        for stroke in FONT.get(ch, []):
            pts = [(x + px * size * 0.56, top + py * size) for px, py in stroke]
            if len(pts) == 1:
                c.ellipse(pts[0][0], pts[0][1], w / 2, w / 2, col)
            else:
                c.polyline(pts, w, col)
        x += adv
    return total


def fluff_puff(c, cx, cy, r):
    c.blob([(cx - r * .55, cy + r * .18, r * .62),
            (cx + r * .55, cy + r * .18, r * .62),
            (cx, cy - r * .3, r * .78)], lw=5)
    c.arc(cx - r * .2, cy + r * .05, r * .42, 0.3, 2.4, 4, FLUFF_S)


def draw():
    c = Canvas(W, H, SS, WALL)
    # room
    c.rect(0, 748, W, 160, FLOOR)
    for i in range(5):
        c.line(0, 780 + i * 32, W, 780 + i * 32, 4, FLOOR_D)
    c.rect(0, 736, W, 14, WALL_D)
    # framed portrait of the cushion, in happier days
    c.rrect_o(64, 78, 196, 196, 10, (255, 248, 226), lw=10, outline=(122, 74, 38))
    c.rrect_o(104, 128, 116, 96, 26, CORAL, lw=6)
    c.ellipse(162, 176, 13, 13, CORAL_D)
    c.line(162, 163, 162, 189, 4, CORAL_D)
    c.line(149, 176, 175, 176, 4, CORAL_D)
    # small wall clock, stopped at the moment of the crime
    c.ellipse_o(884, 168, 62, 62, WHITE, lw=9, outline=(122, 74, 38))
    c.line(884, 168, 884, 126, 8, INK)
    c.line(884, 168, 918, 186, 8, INK)
    c.ellipse(884, 168, 8, 8, RED)

    # sofa
    c.rrect_o(96, 348, 832, 372, 64, TEAL, lw=9)
    for x in (374, 650):
        c.line(x, 386, x, 676, 6, TEAL_D)
    c.rrect_o(96, 348, 832, 92, 46, TEAL_L, lw=7)
    # dog body, planted in the middle of it all
    c.ellipse_o(540, 652, 196, 212, GOLD, lw=9)
    c.ellipse(540, 690, 118, 152, CREAM)
    # left paw pressed to chest: the solemn oath
    c.rot_ellipse_o(452, 612, 52, 104, 32, GOLD, lw=8)
    c.ellipse_o(486, 560, 52, 46, GOLD_L, lw=7)
    for px in (462, 488, 514):
        c.line(px, 528, px, 552, 6, GOLD_D)
    # head, chin high
    c.rot_ellipse_o(392, 412, 64, 156, 16, GOLD_D, lw=8)
    c.rot_ellipse_o(688, 412, 64, 156, -16, GOLD_D, lw=8)
    c.rot_ellipse(398, 428, 34, 116, 16, GOLD)
    c.rot_ellipse(682, 428, 34, 116, -16, GOLD)
    c.ellipse_o(540, 368, 182, 168, GOLD, lw=9)
    c.ellipse(452, 452, 52, 34, (246, 176, 120))   # blush
    c.ellipse(628, 452, 52, 34, (246, 176, 120))
    # muzzle
    c.ellipse_o(540, 452, 112, 82, CREAM, lw=7)
    c.ellipse_o(540, 416, 46, 34, BLACK, lw=5)
    c.ellipse(524, 404, 14, 9, (120, 100, 92))
    c.line(540, 448, 540, 472, 7, INK)
    c.arc(540, 462, 44, 0.35, math.pi - 0.35, 8, INK)  # smug smile
    # one eye serenely closed, the other peeking at the viewer: caught,
    # and completely unbothered about it
    c.arc(462, 348, 34, 0.25, math.pi - 0.25, 10, INK)
    c.ellipse(618, 344, 17, 21, INK)
    c.ellipse(624, 336, 6, 7, WHITE)
    c.arc(618, 338, 36, math.pi + 0.45, 2 * math.pi - 0.45, 9, INK)
    c.arc(462, 314, 38, math.pi + 0.5, 2 * math.pi - 0.5, 8, GOLD_D)
    c.arc(618, 306, 38, math.pi + 0.5, 2 * math.pi - 0.5, 8, GOLD_D)
    # crown of fluff, cushion buttons for jewels
    c.blob([(448, 224, 44), (540, 194, 58), (632, 224, 44),
            (492, 238, 42), (588, 238, 42)], lw=7)
    c.ellipse_o(540, 220, 20, 20, RED, lw=5)
    c.ellipse_o(462, 238, 12, 12, CORAL, lw=4)
    c.ellipse_o(618, 238, 12, 12, CORAL, lw=4)
    # survivor medal: cushion button on a ribbon, worn over the heart
    c.poly_o([(556, 556), (616, 556), (600, 640), (586, 622), (572, 640)], RED, lw=6)
    c.ellipse_o(586, 662, 36, 36, CORAL, lw=7)
    c.ellipse(586, 662, 14, 14, CORAL_D)
    # right paw raised high, clear of ear and sofa: stop. no questions.
    c.rot_ellipse_o(724, 528, 56, 132, -26, GOLD, lw=8)
    c.ellipse_o(806, 384, 68, 78, GOLD_L, lw=8)
    c.ellipse(806, 414, 32, 25, PINK)
    for px, py in ((762, 346), (806, 334), (850, 346)):
        c.ellipse(px, py, 16, 20, PINK)

    # sofa arms + seat front (in front of body base)
    c.rrect_o(52, 528, 158, 330, 56, TEAL, lw=9)
    c.rrect_o(814, 528, 158, 330, 56, TEAL, lw=9)
    c.ellipse(131, 566, 62, 30, TEAL_L)
    c.ellipse(893, 566, 62, 30, TEAL_L)
    # tail wagging over the right arm, delighted with itself
    c.polyline([(706, 786), (796, 776), (862, 726), (896, 656)], 52, INK)
    c.polyline([(706, 786), (796, 776), (862, 726), (896, 656)], 38, GOLD)
    c.polyline([(862, 726), (896, 656)], 30, GOLD_L)
    c.arc(900, 656, 58, -2.0, -0.7, 7, INK)
    c.arc(900, 656, 86, -2.0, -0.8, 7, INK)
    c.rrect_o(150, 812, 724, 96, 30, TEAL_D, lw=8)
    for x in (170, 820):
        c.rect(x, 900, 34, 26, INK)

    # the victim: torn, empty cushion shell slumped on the left seat,
    # burst seam gaping, last of the fluff spilling out
    shell = [(178, 716), (206, 652), (272, 626), (330, 648), (392, 630),
             (428, 686), (412, 762), (344, 800), (246, 798), (188, 766)]
    c.poly_o(shell, CORAL, lw=8)
    c.polyline([(214, 764), (300, 784), (396, 756)], 6, CORAL_D)
    c.polyline([(226, 700), (268, 736), (262, 778)], 6, CORAL_D)
    # gaping burst seam along the top, zipper teeth sprung apart
    c.polyline([(232, 652), (300, 668), (372, 650)], 16, CORAL_D)
    for i in range(6):
        x = 238 + i * 26
        c.line(x, 646, x + 10, 630, 7, WHITE)
        c.line(x + 8, 672, x + 18, 688, 7, WHITE)
    fluff_puff(c, 302, 640, 40)
    fluff_puff(c, 368, 664, 30)

    # fluff mountain he sits in, spilling over the seat and floor
    c.blob([(300, 806, 74), (420, 838, 88), (540, 852, 96), (660, 838, 88),
            (780, 806, 74), (360, 776, 66), (720, 776, 66),
            (480, 806, 72), (600, 806, 72)], lw=7)
    c.arc(420, 838, 52, 0.4, 2.6, 6, FLUFF_S)
    c.arc(660, 838, 52, 0.4, 2.6, 6, FLUFF_S)
    c.arc(540, 856, 60, 0.4, 2.6, 6, FLUFF_S)
    fluff_puff(c, 128, 892, 40)
    fluff_puff(c, 912, 892, 40)
    # hind paws splayed on top of the fluff, entirely at home
    c.rot_ellipse_o(392, 822, 94, 46, -12, GOLD, lw=8)
    c.rot_ellipse_o(688, 822, 94, 46, 12, GOLD, lw=8)
    for px, py in ((350, 806), (392, 798), (434, 806),
                   (646, 806), (688, 798), (730, 806)):
        c.line(px, py - 12, px, py + 16, 6, GOLD_D)
    c.ellipse(392, 836, 34, 18, PINK)   # soles up, zero shame
    c.ellipse(688, 836, 34, 18, PINK)

    # airborne fluff + evidence stuck to the accused
    for cx, cy, r in ((300, 300, 34), (770, 262, 30), (196, 470, 28),
                      (872, 452, 32), (420, 150, 26), (676, 128, 24),
                      (540, 92, 22), (252, 600, 24), (848, 640, 26)):
        fluff_puff(c, cx, cy, r)
    fluff_puff(c, 404, 540, 30)   # on the ear
    fluff_puff(c, 586, 398, 20)   # on the nose, somehow
    fluff_puff(c, 806, 302, 24)   # balanced on the raised paw
    # caption banner: the official statement
    c.rect(0, 916, W, 108, INK)
    c.rect(0, 916, W, 8, RED)
    draw_text(c, "IT EXPLODED. I SURVIVED.", 512, 940, 58, WHITE, w=10)
    return c


def to_png(c):
    ss, Wd = c.ss, c.W
    raw = bytearray()
    buf = c.buf
    for y in range(c.h):
        raw.append(0)
        r0 = (y * ss) * Wd * 3
        r1 = (y * ss + 1) * Wd * 3
        for x in range(c.w):
            i0 = r0 + x * ss * 3
            i1 = r1 + x * ss * 3
            for ch in range(3):
                raw.append((buf[i0 + ch] + buf[i0 + 3 + ch] +
                            buf[i1 + ch] + buf[i1 + 3 + ch] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png = to_png(draw())
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(png)


if __name__ == "__main__":
    main()
