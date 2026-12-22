# SPDX-License-Identifier: MIT
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

Deterministic, stdlib-only picture program for make.fun: draws one original
1024x1024 illustration with a tiny scanline rasterizer and writes it as a PNG
to /output/entry.png (falling back to ./entry.png when /output is absent).
"""

import math
import os
import struct
import zlib

W = H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend_px(self, x, y, color, a):
        if 0 <= x < W and 0 <= y < H and a > 0:
            i = (y * W + x) * 3
            if a >= 1.0:
                self.px[i:i + 3] = bytes(color)
            else:
                b = 1.0 - a
                self.px[i] = int(color[0] * a + self.px[i] * b)
                self.px[i + 1] = int(color[1] * a + self.px[i + 1] * b)
                self.px[i + 2] = int(color[2] * a + self.px[i + 2] * b)

    def span(self, y, x0, x1, color, a=1.0, clip=None):
        """Fill row y from x0..x1 (floats) with 1px antialiased edges."""
        if y < 0 or y >= H:
            return
        if clip is not None:
            cx, cy, r = clip
            dy = y + 0.5 - cy
            if abs(dy) >= r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, cx - half)
            x1 = min(x1, cx + half)
        if x1 < x0:
            return
        ix0 = max(0, int(math.floor(x0)))
        ix1 = min(W - 1, int(math.ceil(x1)))
        row = y * W * 3
        solid0 = max(ix0, int(math.ceil(x0)))
        solid1 = min(ix1, int(math.floor(x1)))
        if a >= 1.0 and solid1 >= solid0:
            self.px[row + solid0 * 3:row + (solid1 + 1) * 3] = bytes(color) * (solid1 - solid0 + 1)
        elif solid1 >= solid0:
            for x in range(solid0, solid1 + 1):
                self.blend_px(x, y, color, a)
        for x in range(ix0, solid0):
            cov = min(1.0, max(0.0, x + 1 - x0))
            self.blend_px(x, y, color, a * cov)
        for x in range(solid1 + 1, ix1 + 1):
            cov = min(1.0, max(0.0, x1 - x))
            self.blend_px(x, y, color, a * cov)

    def gradient(self, top, bottom):
        for y in range(H):
            t = y / (H - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.px[y * W * 3:(y + 1) * W * 3] = bytes(c) * W

    def ellipse(self, cx, cy, rx, ry, color, a=1.0, rot=0.0, clip=None):
        if rot == 0.0:
            for y in range(int(cy - ry - 1), int(cy + ry + 2)):
                dy = (y + 0.5 - cy) / ry
                if abs(dy) >= 1.0:
                    continue
                half = rx * math.sqrt(1.0 - dy * dy)
                self.span(y, cx - half, cx + half, color, a, clip)
        else:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(72):
                t = 2 * math.pi * i / 72
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.polygon(pts, color, a, clip)

    def circle(self, cx, cy, r, color, a=1.0, clip=None):
        self.ellipse(cx, cy, r, r, color, a, 0.0, clip)

    def polygon(self, pts, color, a=1.0, clip=None):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys) - 1), int(max(ys) + 2)):
            yc = y + 0.5
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], color, a, clip)

    def capsule(self, x1, y1, x2, y2, r, color, a=1.0, clip=None):
        ang = math.atan2(y2 - y1, x2 - x1)
        pts = []
        for i in range(13):
            t = ang - math.pi / 2 + math.pi * i / 12
            pts.append((x2 + r * math.cos(t), y2 + r * math.sin(t)))
        for i in range(13):
            t = ang + math.pi / 2 + math.pi * i / 12
            pts.append((x1 + r * math.cos(t), y1 + r * math.sin(t)))
        self.polygon(pts, color, a, clip)

    def polyline(self, pts, r, color, a=1.0, clip=None):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, color, a, clip)
        for x, y in pts:
            self.circle(x, y, r, color, a, clip)

    def bezier(self, p0, p1, p2, p3, r, color, a=1.0, clip=None, steps=40):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.polyline(pts, r, color, a, clip)
        return pts

    def arc(self, cx, cy, r, width, a0, a1, color, a=1.0, clip=None):
        pts = []
        steps = max(8, int(abs(a1 - a0) * 24))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            pts.append((cx + (r + width / 2) * math.cos(t), cy + (r + width / 2) * math.sin(t)))
        for i in range(steps, -1, -1):
            t = a0 + (a1 - a0) * i / steps
            pts.append((cx + (r - width / 2) * math.cos(t), cy + (r - width / 2) * math.sin(t)))
        self.polygon(pts, color, a, clip)

    def rrect(self, x, y, w, h, r, color, a=1.0, clip=None):
        self.polygon([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                      (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)], color, a, clip)
        for cx, cy in [(x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)]:
            self.circle(cx, cy, r, color, a, clip)

    def sparkle(self, cx, cy, r, color, a=1.0):
        pts = []
        for i in range(8):
            t = math.pi * i / 4
            rad = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rad * math.cos(t), cy + rad * math.sin(t)))
        self.polygon(pts, color, a)

    def heart(self, cx, cy, s, color, a=1.0):
        self.circle(cx - s * 0.45, cy - s * 0.25, s * 0.52, color, a)
        self.circle(cx + s * 0.45, cy - s * 0.25, s * 0.52, color, a)
        self.polygon([(cx - s * 0.92, cy - s * 0.05), (cx + s * 0.92, cy - s * 0.05),
                      (cx, cy + s * 1.05)], color, a)


FONT = {
    "R": ["1110", "1001", "1001", "1110", "1010", "1001", "1001"],
    "A": ["0110", "1001", "1001", "1111", "1001", "1001", "1001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "E": ["1111", "1000", "1000", "1110", "1000", "1000", "1111"],
    "N": ["1001", "1101", "1011", "1001", "1001", "1001", "1001"],
    "C": ["0111", "1000", "1000", "1000", "1000", "1000", "0111"],
    "O": ["0110", "1001", "1001", "1001", "1001", "1001", "0110"],
    "G": ["0111", "1000", "1000", "1011", "1001", "1001", "0111"],
    "I": ["111", "010", "010", "010", "010", "010", "111"],
    "-": ["000", "000", "000", "111", "000", "000", "000"],
    "1": ["010", "110", "010", "010", "010", "010", "111"],
    " ": ["000"] * 7,
}


def text(c, s, cx, cy, scale, color):
    widths = [len(FONT[ch][0]) for ch in s]
    total = (sum(widths) + len(s) - 1) * scale
    x = cx - total / 2
    for ch, wch in zip(s, widths):
        for row, line in enumerate(FONT[ch]):
            for col, bit in enumerate(line):
                if bit == "1":
                    c.rrect(x + col * scale, cy - 3.5 * scale + row * scale,
                            scale * 0.92, scale * 0.92, scale * 0.25, color)
        x += (wch + 1) * scale


def draw():
    c = Canvas()
    # palette
    ink = hx("#22304a")
    orange = hx("#e8913a")
    orange_d = hx("#c96f24")
    cream = hx("#fff3df")
    pink = hx("#f6a8b8")
    suit = hx("#f4f6f8")
    suit_sh = hx("#cfd9e2")
    suit_line = hx("#9fb2c4")
    red = hx("#d93a3a")
    noodle = hx("#ffd968")
    noodle_d = hx("#e8a93c")

    # ---- cabin wall ----
    c.gradient(hx("#2a4460"), hx("#14263c"))
    c.rrect(28, 28, 968, 968, 42, hx("#33506e"), 0.55)
    c.rrect(28, 28, 968, 968, 42, ink, 0.0)
    for x in (70, 954):
        for y in (70, 512, 954):
            c.circle(x, y, 9, hx("#7e97ad"))
            c.circle(x - 3, y - 3, 3.5, hx("#c8d8e6"))
    # wall panel lines + pipe
    c.capsule(60, 120, 420, 120, 5, hx("#1d344e"), 0.8)
    c.capsule(60, 900, 400, 900, 5, hx("#1d344e"), 0.8)
    c.capsule(60, 64, 964, 64, 13, hx("#496a86"))
    c.capsule(60, 58, 964, 58, 5, hx("#6f8fa9"))
    for x in (220, 520, 820):
        c.rrect(x, 44, 26, 42, 6, hx("#38536e"))

    # ---- porthole with Earth ----
    wx, wy, wr = 688, 348, 302
    c.circle(wx, wy + 14, wr + 16, hx("#0d1c2e"), 0.45)          # drop shadow
    c.circle(wx, wy, wr + 16, hx("#8fa9bd"))                      # outer ring
    c.circle(wx, wy, wr + 16, ink, 0.0)
    c.circle(wx, wy, wr - 6, hx("#5d7d95"))
    c.circle(wx, wy, wr - 34, hx("#071426"))                      # space
    clip = (wx, wy, wr - 34)
    stars = [(520, 180, 4), (600, 130, 3), (760, 150, 5), (860, 220, 3.5),
             (900, 330, 4), (560, 300, 3), (660, 220, 3), (820, 120, 3),
             (470, 250, 3), (920, 450, 3.5), (500, 430, 3)]
    for sx, sy, sr in stars:
        c.circle(sx, sy, sr, hx("#ffffff"), 0.9, clip)
    c.sparkle(845, 175, 17, hx("#ffe9a8"), 0.95)
    c.sparkle(545, 205, 12, hx("#cfeaff"), 0.9)
    # Earth
    ex, ey, er = 705, 585, 305
    c.circle(ex, ey, er, hx("#2f7fd0"), 1.0, clip)
    c.circle(ex - 60, ey - 70, er - 60, hx("#45a3e8"), 0.55, clip)
    land = hx("#57b96a")
    land_d = hx("#3d9950")
    for (lx, ly, lrx, lry, rot) in [(600, 445, 62, 34, -0.5), (655, 420, 40, 24, 0.3),
                                     (715, 505, 46, 66, 0.4), (845, 445, 54, 30, 0.3),
                                     (650, 590, 42, 28, -0.3), (805, 595, 58, 38, 0.2),
                                     (560, 535, 30, 48, 0.5), (880, 540, 34, 52, -0.4)]:
        c.ellipse(lx, ly, lrx, lry, land_d, 1.0, rot, clip)
        c.ellipse(lx - 6, ly - 6, lrx * 0.82, lry * 0.82, land, 1.0, rot, clip)
    for (cx_, cy_, crx) in [(615, 485, 62), (770, 420, 54), (860, 515, 58),
                             (685, 625, 70), (555, 605, 42), (795, 655, 54)]:
        c.ellipse(cx_, cy_, crx, crx * 0.30, hx("#ffffff"), 0.82, 0.0, clip)
        c.ellipse(cx_ - crx * 0.3, cy_ - 12, crx * 0.45, crx * 0.24, hx("#ffffff"), 0.82, 0.0, clip)
    c.arc(ex, ey, er - 4, 12, math.pi * 1.08, math.pi * 1.92, hx("#9fdcff"), 0.9, clip)
    # porthole bolts + glass shine
    for i in range(10):
        t = 2 * math.pi * i / 10 + 0.31
        bx, by = wx + (wr - 20) * math.cos(t), wy + (wr - 20) * math.sin(t)
        c.circle(bx, by, 10, hx("#6d8aa1"))
        c.circle(bx - 3, by - 3, 4, hx("#d7e6f2"))
    c.arc(wx, wy, wr - 70, 26, math.pi * 1.12, math.pi * 1.45, hx("#ffffff"), 0.16, clip)

    # ---- floating crumbs / peas behind corgi ----
    for (fx, fy, fr, fc) in [(150, 300, 11, hx("#7ed957")), (120, 470, 9, hx("#7ed957")),
                             (905, 760, 12, hx("#7ed957")), (855, 845, 9, noodle),
                             (170, 780, 10, hx("#ff9f43")), (930, 620, 8, hx("#ff9f43"))]:
        c.circle(fx, fy, fr, fc)
        c.circle(fx - fr * 0.35, fy - fr * 0.35, fr * 0.35, hx("#ffffff"), 0.55)
    c.sparkle(140, 620, 15, hx("#ffe9a8"), 0.9)
    c.sparkle(905, 150, 14, hx("#ffffff"), 0.85)

    # soft shadow under the floating corgi
    for i, a in enumerate((0.10, 0.10, 0.12)):
        c.ellipse(430, 905 - i * 6, 300 - i * 34, 44 - i * 7, hx("#06121f"), a)

    # ---- backpack + hose (behind body) ----
    c.rrect(178, 470, 150, 280, 44, hx("#b9c9d6"))
    c.rrect(196, 492, 114, 236, 32, hx("#d7e3ec"))
    c.rrect(216, 520, 74, 60, 14, hx("#7fd0e8"))
    c.circle(253, 640, 26, red)
    c.circle(253, 640, 15, hx("#ff7b6b"))
    c.bezier((300, 560), (190, 640), (210, 760), (330, 800), 17, hx("#8fa9bd"))
    c.bezier((300, 560), (190, 640), (210, 760), (330, 800), 8, hx("#c3d4e2"))

    # ---- legs kicking (behind belly, in front of pack) ----
    c.capsule(350, 770, 268, 862, 52, suit)
    c.capsule(350, 770, 268, 862, 52, suit_sh, 0.0)
    c.ellipse(252, 880, 62, 40, hx("#e86a4a"), 1.0, -0.5)         # boot L
    c.ellipse(238, 894, 58, 26, hx("#c24e32"), 1.0, -0.5)
    c.capsule(500, 785, 585, 858, 52, suit)
    c.ellipse(606, 876, 62, 40, hx("#e86a4a"), 1.0, 0.45)         # boot R
    c.ellipse(620, 890, 58, 26, hx("#c24e32"), 1.0, 0.45)
    c.arc(320, 812, 46, 10, 0.4, 2.6, suit_line, 0.8)
    c.arc(545, 818, 46, 10, 0.6, 2.8, suit_line, 0.8)

    # ---- tail nub ----
    c.circle(238, 700, 44, orange)
    c.circle(228, 688, 30, cream)

    # ---- suit body ----
    c.ellipse(425, 635, 198, 222, suit)
    c.ellipse(470, 675, 160, 185, suit_sh, 0.55)
    c.ellipse(425, 635, 198, 222, suit, 0.0)
    c.ellipse(398, 610, 150, 180, hx("#ffffff"), 0.85)
    c.ellipse(425, 700, 118, 128, hx("#e8f0f6"))                  # belly
    c.arc(425, 635, 196, 7, 0.15, math.pi - 0.15, suit_line, 0.55)
    # belt + stripes
    c.arc(425, 700, 150, 20, 0.25, math.pi - 0.25, hx("#3f6d96"), 1.0)
    c.rrect(398, 822, 54, 34, 9, hx("#ffd23f"))
    c.rrect(410, 830, 30, 18, 5, hx("#3f6d96"))
    # chest control pack
    c.rrect(338, 545, 178, 128, 26, hx("#dfe9f1"))
    c.rrect(338, 545, 178, 128, 26, suit_line, 0.0)
    c.rrect(356, 562, 88, 52, 12, hx("#17324a"))
    c.polyline([(366, 596), (386, 578), (402, 600), (418, 572), (434, 592)], 5, hx("#5eead4"))
    for i, bc in enumerate([red, hx("#ffd23f"), hx("#57b96a")]):
        c.circle(472, 578 + i * 34, 13, bc)
        c.circle(468, 574 + i * 34, 4.5, hx("#ffffff"), 0.7)
    for i in range(4):
        c.rrect(358 + i * 24, 630, 15, 26, 5, hx("#9fb2c4"))
    # mission patch on the belly, clear of the arm
    c.circle(562, 700, 38, hx("#2f6fb2"))
    c.circle(562, 700, 31, hx("#45a3e8"))
    c.ellipse(552, 692, 19, 12, land, 1.0, -0.4)
    c.ellipse(574, 710, 14, 9, land, 1.0, 0.3)
    c.arc(562, 700, 38, 6, 0, 2 * math.pi, hx("#ffd23f"))
    # visible air hose from collar down the left side to the backpack
    c.bezier((312, 565), (215, 610), (222, 725), (305, 775), 16, hx("#8fa9bd"))
    c.bezier((312, 565), (215, 610), (222, 725), (305, 775), 7, hx("#c3d4e2"))

    # ---- left arm waving ----
    c.capsule(300, 585, 205, 480, 46, suit)
    c.arc(252, 532, 44, 9, 2.6, 5.2, suit_line, 0.8)
    c.circle(196, 462, 40, orange)                                # paw
    for (tx, ty) in [(168, 432), (196, 422), (224, 434)]:
        c.circle(tx, ty, 17, orange)
    c.ellipse(196, 470, 22, 17, pink)                             # pad
    for (tx, ty) in [(172, 442), (196, 436), (220, 444)]:
        c.circle(tx, ty, 7.5, pink)

    # ---- head ----
    hx_c, hy_c = 425, 372
    # ears
    c.polygon([(300, 330), (268, 168), (392, 238)], orange_d)
    c.polygon([(310, 312), (290, 205), (372, 252)], orange)
    c.polygon([(318, 296), (306, 228), (356, 258)], pink)
    c.polygon([(552, 330), (586, 168), (462, 238)], orange_d)
    c.polygon([(542, 312), (564, 205), (482, 252)], orange)
    c.polygon([(534, 296), (548, 228), (498, 258)], pink)
    c.ellipse(hx_c, hy_c, 168, 150, orange)
    c.ellipse(hx_c - 18, hy_c - 26, 140, 118, hx("#f2a54e"), 0.8)
    # white blaze + muzzle + cheeks
    c.ellipse(hx_c, hy_c - 62, 44, 82, cream)
    c.ellipse(hx_c - 92, hy_c + 62, 74, 62, cream)
    c.ellipse(hx_c + 92, hy_c + 62, 74, 62, cream)
    c.ellipse(hx_c, hy_c + 78, 92, 66, cream)
    # blush
    c.ellipse(hx_c - 118, hy_c + 52, 30, 17, pink, 0.75, -0.25)
    c.ellipse(hx_c + 118, hy_c + 52, 30, 17, pink, 0.75, 0.25)
    # happy closed-ish eyes looking toward noodles (big, shiny)
    for exx in (hx_c - 66, hx_c + 66):
        c.ellipse(exx, hy_c - 8, 21, 27, ink)
        c.circle(exx + 7, hy_c - 18, 8, hx("#ffffff"))
        c.circle(exx - 6, hy_c + 4, 4, hx("#ffffff"), 0.85)
    c.arc(hx_c - 66, hy_c - 44, 26, 8, math.pi * 1.15, math.pi * 1.85, orange_d)
    c.arc(hx_c + 66, hy_c - 44, 26, 8, math.pi * 1.15, math.pi * 1.85, orange_d)
    # nose + open smiling mouth with tongue
    c.ellipse(hx_c, hy_c + 52, 27, 19, ink)
    c.ellipse(hx_c - 8, hy_c + 45, 9, 6, hx("#5a6b80"))
    c.polygon([(hx_c - 52, hy_c + 78), (hx_c + 52, hy_c + 78), (hx_c + 34, hy_c + 128),
               (hx_c, hy_c + 140), (hx_c - 34, hy_c + 128)], hx("#7c3f36"))
    c.ellipse(hx_c, hy_c + 122, 30, 20, hx("#f28ba8"))            # tongue
    c.capsule(hx_c, hy_c + 108, hx_c, hy_c + 130, 3.5, hx("#d96b8c"))
    c.rrect(hx_c - 30, hy_c + 76, 60, 17, 7, hx("#ffffff"))       # teeth
    c.capsule(hx_c, hy_c + 78, hx_c, hy_c + 91, 3, hx("#d8e2ea"))

    # ---- helmet glass over head ----
    gx, gy, gr = hx_c, hy_c - 12, 218
    c.circle(gx, gy, gr, hx("#bfe6ff"), 0.13)
    c.arc(gx, gy, gr - 6, 17, 0, 2 * math.pi, hx("#e8f1f7"))
    c.arc(gx, gy, gr - 6, 17, math.pi * 0.95, math.pi * 1.55, hx("#ffffff"))
    c.arc(gx, gy, gr - 42, 20, math.pi * 1.08, math.pi * 1.42, hx("#ffffff"), 0.35)
    c.arc(gx, gy, gr - 78, 12, math.pi * 1.14, math.pi * 1.34, hx("#ffffff"), 0.22)
    # helmet lamp + mic
    c.rrect(gx - gr - 6, gy - 26, 34, 52, 12, hx("#e86a4a"))
    c.circle(gx - gr + 4, gy, 11, hx("#fff3b0"))
    c.bezier((gx + 150, gy + 150), (gx + 120, gy + 205), (gx + 60, gy + 205),
             (gx + 42, gy + 118), 7, ink, 0.75)
    c.circle(gx + 40, gy + 112, 11, ink)
    # collar ring (slim, sits under the chin without hiding the chest pack)
    c.ellipse(gx, gy + gr - 4, 96, 18, hx("#c9d8e4"))
    c.ellipse(gx, gy + gr - 10, 96, 15, hx("#eef4f9"))

    # ---- ramen cup (front, lower right) ----
    cup_x, cup_y = 735, 668
    c.ellipse(cup_x, cup_y + 196, 150, 30, hx("#06121f"), 0.28)  # shadow
    # steam curls
    for i, sx in enumerate((672, 798)):
        c.bezier((sx, cup_y - 88), (sx - 20, cup_y - 128), (sx + 20, cup_y - 158),
                 (sx - 6, cup_y - 196), 5.5, hx("#ffffff"), 0.30)
    c.heart(838, 468, 17, pink, 0.95)
    c.heart(628, 438, 13, pink, 0.9)
    # cup body
    c.polygon([(cup_x - 132, cup_y), (cup_x + 132, cup_y),
               (cup_x + 98, cup_y + 188), (cup_x - 98, cup_y + 188)], red)
    c.polygon([(cup_x + 40, cup_y), (cup_x + 132, cup_y),
               (cup_x + 98, cup_y + 188), (cup_x + 30, cup_y + 188)], hx("#b92c2c"), 0.85)
    c.polygon([(cup_x - 124, cup_y + 58), (cup_x + 124, cup_y + 58),
               (cup_x + 117, cup_y + 96), (cup_x - 117, cup_y + 96)], hx("#ffffff"))
    text(c, "RAMEN", cup_x, cup_y + 77, 5.4, red)
    c.circle(cup_x, cup_y + 142, 33, hx("#ffffff"))
    c.arc(cup_x, cup_y + 142, 20, 7, 0, 2 * math.pi, noodle_d)
    c.arc(cup_x, cup_y + 142, 10, 6, 0, 2 * math.pi, noodle)
    c.circle(cup_x, cup_y + 142, 4.5, red)
    # rim + soup + noodle mound
    c.ellipse(cup_x, cup_y, 140, 40, hx("#ffffff"))
    c.ellipse(cup_x, cup_y, 126, 33, hx("#e8862e"))
    c.ellipse(cup_x - 18, cup_y - 6, 96, 30, noodle)
    for i in range(7):
        yy = cup_y - 24 + i * 7
        pts = [(cup_x - 92 + j * 23, yy + (7 if j % 2 else -7)) for j in range(9)]
        c.polyline(pts, 5.5, noodle_d if i % 2 else noodle)
    # egg + narutomaki + greens on top
    c.ellipse(cup_x - 78, cup_y - 16, 34, 24, hx("#ffffff"), 1.0, -0.3)
    c.circle(cup_x - 78, cup_y - 18, 14, hx("#ffb703"))
    c.circle(cup_x + 84, cup_y - 12, 24, hx("#ffffff"))
    c.arc(cup_x + 84, cup_y - 12, 13, 6, 0, 2 * math.pi, pink)
    c.circle(cup_x + 84, cup_y - 12, 4.5, hx("#f2789f"))
    for (gx2, gy2) in [(700, 640), (760, 632), (728, 652), (800, 648)]:
        c.circle(gx2, gy2, 8, hx("#57b96a"))
        c.circle(gx2, gy2, 4, hx("#a7e8b0"))

    # ---- right arm + paw holding chopsticks ----
    c.capsule(560, 620, 648, 552, 46, suit)
    c.arc(604, 586, 44, 9, -0.6, 1.9, suit_line, 0.8)
    # chopsticks (behind paw fingers, tips at noodle bundle)
    c.capsule(618, 512, 782, 470, 8, hx("#8a5a33"))
    c.capsule(626, 544, 788, 512, 8, hx("#a06a3c"))
    c.capsule(618, 512, 782, 470, 3, hx("#c08b52"))
    # noodle bundle lifted by chopsticks, strands falling to cup
    for i, off in enumerate((-26, -13, 0, 13, 26)):
        pts = []
        for j in range(13):
            t = j / 12
            x = 778 + off * (1 - t * 0.4) + 13 * math.sin(t * 9 + i * 1.7)
            y = 492 + t * 158
            pts.append((x, y))
        c.polyline(pts, 6, noodle if i % 2 else noodle_d)
    c.ellipse(778, 492, 42, 24, noodle)
    c.ellipse(778, 486, 34, 18, hx("#ffe08a"))
    # one heroic strand from bundle all the way to the mouth
    c.bezier((752, 484), (640, 430), (560, 520), (478, 462), 7, noodle_d)
    c.bezier((752, 484), (640, 430), (560, 520), (478, 462), 3.5, noodle)
    c.circle(478, 462, 9, noodle)
    # paw gripping
    c.circle(640, 540, 40, orange)
    for (tx, ty) in [(612, 512), (640, 502), (668, 514)]:
        c.circle(tx, ty, 17, orange)
    c.ellipse(640, 552, 21, 16, pink)
    c.capsule(614, 524, 666, 520, 7, orange_d, 0.65)

    # ---- escaping droplet + noodle loop in zero-g ----
    for (dx, dy, dr) in [(845, 545, 10), (878, 600, 7), (600, 700, 8), (655, 770, 6)]:
        c.circle(dx, dy, dr, hx("#ffd23f"), 0.92)
        c.circle(dx - dr * 0.35, dy - dr * 0.35, dr * 0.35, hx("#ffffff"), 0.8)
    c.bezier((868, 690), (930, 640), (905, 770), (845, 745), 6, noodle)
    c.circle(868, 690, 8, noodle_d)
    # motion dashes showing drift
    for i in range(3):
        c.arc(425, 640, 300 + i * 34, 7, math.pi * 1.18, math.pi * 1.38,
              hx("#9fd8ff"), 0.5 - i * 0.12)
    c.sparkle(120, 180, 16, hx("#ffffff"), 0.9)
    c.sparkle(950, 900, 15, hx("#ffe9a8"), 0.9)
    text(c, "CORGI-1", 535, 760, 3.4, hx("#3f6d96"))
    return c


def write_png(c, path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(canvas, path)
    print(f"wrote {path} ({size} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
