#!/usr/bin/env python3
"""Caught red-pawed: a guilty Christmas dog, drawn with pure stdlib.

No Pillow, no numpy -- the grader's python3.13 has neither. Everything is
rasterised by hand into a bytearray at 2x supersample, box-downsampled to
1024x1024 and encoded as PNG with zlib + struct only.
"""
import math
import os
import random
import struct
import zlib

OUT = 1024          # final image edge
SS = 2              # supersample factor
W = OUT * SS        # working canvas edge (2048)

INK = (58, 36, 21)  # cartoon outline brown


class Canvas:
    """Tiny RGB rasteriser. All public coords are in 1024-space."""

    def __init__(self):
        self.buf = bytearray(W * W * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=255):
        """Fill one horizontal run on working-canvas row y."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = (r * alpha + buf[i] * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255

    def fill_all(self, color):
        self.buf[:] = bytes(color) * (W * W)

    def vgradient(self, top, bottom, y0=0, y1=OUT):
        """Vertical gradient band between two 1024-space rows."""
        ya, yb = int(y0 * SS), int(y1 * SS)
        span = max(1, yb - ya)
        for y in range(ya, min(yb, W)):
            t = (y - ya) / span
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(y, 0, W - 1, c)

    # -- shapes ---------------------------------------------------------
    def rect(self, x, y, w, h, color, alpha=255):
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x0, x1, color, alpha)

    def polygon(self, pts, color, alpha=255):
        """Scanline even-odd fill; pts in 1024-space."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(W - 1, int(math.ceil(max(ys))))
        edges = list(zip(p, p[1:] + p[:1]))
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    nodes.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(math.ceil(nodes[i] - 0.5)),
                           int(math.floor(nodes[i + 1] - 0.5)), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        if rot:
            ca, sa = math.cos(rot), math.sin(rot)
            pts = []
            for i in range(56):
                a = 2 * math.pi * i / 56
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.polygon(pts, color, alpha)
            return
        cxw, cyw, rxw, ryw = cx * SS, cy * SS, rx * SS, ry * SS
        y_lo = max(0, int(math.floor(cyw - ryw)))
        y_hi = min(W - 1, int(math.ceil(cyw + ryw)))
        for y in range(y_lo, y_hi + 1):
            dy = (y + 0.5 - cyw) / ryw
            if abs(dy) >= 1.0:
                continue
            dx = rxw * math.sqrt(1.0 - dy * dy)
            self._span(y, int(math.ceil(cxw - dx - 0.5)),
                       int(math.floor(cxw + dx - 0.5)), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def line(self, a, b, width, color, alpha=255):
        """Thick capsule segment from a to b (1024-space)."""
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(ax + nx, ay + ny), (bx + nx, by + ny),
                      (bx - nx, by - ny), (ax - nx, ay - ny)], color, alpha)
        self.circle(ax, ay, width / 2, color, alpha)
        self.circle(bx, by, width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255, rot=0.0):
        """Elliptical arc stroked as a polyline; angles in radians."""
        ca, sa = math.cos(rot), math.sin(rot)
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polyline(pts, width, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=255):
        r = min(r, w / 2, h / 2)
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    # -- outlined cartoon helpers ---------------------------------------
    def blob(self, cx, cy, rx, ry, fill, lw=5, rot=0.0, alpha=255):
        """Ellipse with ink outline (outline drawn first, slightly bigger)."""
        self.ellipse(cx, cy, rx + lw / 2, ry + lw / 2, INK, alpha, rot)
        self.ellipse(cx, cy, rx - lw / 2, ry - lw / 2, fill, alpha, rot)

    def shape(self, pts, fill, lw=5, alpha=255):
        """Polygon fill with ink outline stroked along its edges."""
        self.polygon(pts, fill, alpha)
        if lw:
            self.polyline(pts + pts[:1], lw, INK, alpha)

    def star(self, cx, cy, r, fill, lw=4, rot=-math.pi / 2):
        pts = []
        for i in range(10):
            rad = r if i % 2 == 0 else r * 0.45
            a = rot + i * math.pi / 5
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.shape(pts, fill, lw)

    def splat(self, cx, cy, r, color, rng, drips=2, alpha=255):
        """Irregular sauce splat with a couple of drips running down."""
        pts = []
        for i in range(14):
            a = 2 * math.pi * i / 14
            rad = r * rng.uniform(0.74, 1.06)
            pts.append((cx + rad * math.cos(a), cy + rad * 0.8 * math.sin(a)))
        self.polygon(pts, color, alpha)
        for _ in range(drips):
            dx = rng.uniform(-0.6, 0.6) * r
            dw = rng.uniform(0.16, 0.3) * r
            dh = rng.uniform(0.7, 1.6) * r
            self.rrect(cx + dx - dw / 2, cy, dw, dh, dw / 2, color, alpha)

    def pawprint(self, cx, cy, s, color, alpha=200, rot=0.0):
        """One gravy pawprint: main pad plus four toe beans."""
        ca, sa = math.cos(rot), math.sin(rot)

        def place(dx, dy):
            return cx + dx * ca - dy * sa, cy + dx * sa + dy * ca

        px, py = place(0, 0.30 * s)
        self.ellipse(px, py, 0.50 * s, 0.40 * s, color, alpha, rot)
        for dx, dy, tr in ((-0.74, -0.30, 0.19), (-0.26, -0.62, 0.22),
                           (0.26, -0.62, 0.22), (0.74, -0.30, 0.19)):
            tx, ty = place(dx * s, dy * s)
            self.ellipse(tx, ty, tr * s, tr * 1.25 * s, color, alpha, rot)

    # -- output ---------------------------------------------------------
    def downsample(self):
        """Box-average the 2048 canvas down to 1024 RGB rows."""
        src, out = self.buf, bytearray(OUT * OUT * 3)
        row = W * 3
        for y in range(OUT):
            s0 = (2 * y) * row
            s1 = s0 + row
            d = y * OUT * 3
            for x in range(OUT):
                i = s0 + x * 6
                j = s1 + x * 6
                o = d + x * 3
                out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    """Encode 1024x1024 RGB bytes as PNG (filter 0 rows, zlib IDAT)."""
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)
    return len(png)


# ---------------------------------------------------------------- palette
WALL_TOP = (38, 84, 78)
WALL_BOT = (24, 62, 58)
FLOOR = (122, 74, 40)
FLOOR_DK = (96, 56, 30)
RUG = (156, 32, 40)
RUG_RIM = (212, 164, 74)
TREE = (22, 102, 58)
TREE_DK = (16, 80, 44)
GOLD = (246, 196, 66)
RED = (198, 34, 44)
CREAM = (250, 240, 220)
FUR = (206, 150, 88)
FUR_DK = (168, 108, 56)
FUR_LT = (244, 222, 182)
GRAVY = (110, 62, 26)
CRAN = (158, 24, 44)
BONE = (252, 246, 230)
BULBS = [(246, 196, 66), (240, 92, 92), (96, 178, 246),
         (120, 220, 160), (246, 150, 200)]


def backdrop(cv, rng):
    cv.vgradient(WALL_TOP, WALL_BOT, 0, 740)
    for _ in range(90):  # faint wall sparkle
        cv.circle(rng.uniform(0, OUT), rng.uniform(0, 700),
                  rng.uniform(1.2, 2.6), (210, 230, 200), alpha=70)
    # wooden floor
    cv.rect(0, 735, OUT, OUT - 735, FLOOR)
    cv.line((0, 735), (OUT, 735), 6, INK)
    for i, y in enumerate((790, 855, 930)):
        cv.line((0, y), (OUT, y - 14), 4, FLOOR_DK)
        for x in range(60 + i * 170, OUT, 330):
            cv.line((x, y - 2), (x - 8, y + 52), 4, FLOOR_DK)
    # rug the dog is sitting on
    cv.ellipse(400, 1010, 470, 190, RUG_RIM)
    cv.ellipse(400, 1006, 452, 178, RUG)
    cv.ellipse(400, 1002, 400, 150, (140, 28, 36))
    # soft contact shadow under the dog
    cv.ellipse(512, 965, 330, 62, (90, 20, 26), alpha=120)


def string_lights(cv, rng):
    """Two sagging swags of coloured bulbs across the top."""
    swags = [((-30, 30), (360, 150), (700, 26)),
             ((640, 20), (880, 128), (1060, 40))]
    n = 0
    for (ax, ay), (mx, my), (bx, by) in swags:
        pts = []
        for i in range(41):
            t = i / 40
            x = (1 - t) ** 2 * ax + 2 * (1 - t) * t * mx + t ** 2 * bx
            y = (1 - t) ** 2 * ay + 2 * (1 - t) * t * my + t ** 2 * by
            pts.append((x, y))
        cv.polyline(pts, 3.5, (30, 44, 40))
        for i in range(2, 40, 4):
            x, y = pts[i]
            col = BULBS[n % len(BULBS)]
            n += 1
            cv.circle(x, y + 22, 30, col, alpha=52)       # glow
            cv.rrect(x - 5, y + 2, 10, 12, 3, (40, 40, 40))
            cv.blob(x, y + 27, 13, 16, col, lw=4)
            cv.circle(x - 4, y + 20, 4, (255, 255, 255), alpha=200)


def tree_and_gifts(cv, rng):
    """Leaning Christmas tree on the left, gifts + fallen candle below."""
    # trunk + pot
    cv.shape([(96, 700), (150, 700), (158, 790), (88, 790)], (150, 44, 40), 5)
    cv.rect(84, 688, 78, 24, RED)
    cv.polyline([(84, 688), (162, 688), (162, 712), (84, 712), (84, 688)], 5, INK)
    # three jagged tiers, leaning slightly right as they rise
    tiers = [((123, 120), 96, 210), ((112, 300), 150, 250), ((100, 480), 196, 250)]
    for (cx, top), half, height in tiers:
        pts = [(cx, top)]
        steps = 4
        for i in range(1, steps + 1):            # right jagged edge down
            t = i / steps
            pts.append((cx + half * t, top + height * t - 26))
            pts.append((cx + half * t - 34, top + height * t))
        pts.append((cx - half, top + height))
        for i in range(steps, 0, -1):            # left jagged edge up
            t = i / steps
            pts.append((cx - half * t + 34, top + height * t))
            pts.append((cx - half * t, top + height * t - 26))
        cv.shape(pts, TREE, 6)
        cv.polygon([(cx, top + 14), (cx + half * 0.55, top + height - 8),
                    (cx - half * 0.2, top + height - 8)], TREE_DK, alpha=110)
    cv.star(128, 104, 40, GOLD, 5, rot=-math.pi / 2 + 0.28)  # crooked star
    # gold garlands
    for cy, rx in ((300, 88), (478, 126), (640, 156)):
        cv.arc(108, cy - 66, rx, 92, math.radians(18), math.radians(162),
               5, GOLD)
    # ornaments
    spots = [(150, 238), (84, 352), (176, 420), (66, 520), (140, 556),
             (222, 600), (96, 646), (186, 668), (52, 622)]
    for i, (x, y) in enumerate(spots):
        col = BULBS[(i * 2 + 1) % len(BULBS)]
        cv.circle(x, y, 24, col, alpha=48)
        cv.blob(x, y, 14, 14, col, lw=4)
        cv.circle(x - 5, y - 5, 4, (255, 255, 255), alpha=210)
    # wrapped gift, bottom-left, knocked askew
    gift = [(18, 852), (168, 826), (186, 946), (36, 972)]
    cv.shape(gift, (44, 128, 168), 6)
    cv.line((96, 838), (112, 960), 22, GOLD)
    cv.line((26, 906), (178, 880), 22, GOLD)
    cv.blob(100, 836, 17, 12, RED, lw=4, rot=0.5)
    cv.blob(122, 832, 17, 12, RED, lw=4, rot=-0.5)
    # fallen candle with a still-burning, leaning flame
    cv.shape([(118, 884), (152, 876), (146, 796), (124, 800)], CREAM, 5)
    cv.splat(136, 884, 26, CREAM, rng, drips=0)
    cv.ellipse(140, 762, 15, 30, (250, 170, 50), rot=0.45)
    cv.ellipse(142, 768, 8, 18, (252, 222, 120), rot=0.45)
    cv.circle(140, 764, 44, (250, 190, 80), alpha=42)



def bone(cv, a, b, w=13):
    """A cartoon bone: shaft with double knobs at the far end."""
    cv.line(a, b, w + 7, INK)
    cv.line(a, b, w, BONE)
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln, dx / ln
    for s in (-1, 1):
        cx, cy = b[0] + nx * w * 0.62 * s, b[1] + ny * w * 0.62 * s
        cv.blob(cx, cy, w * 0.72, w * 0.72, BONE, lw=5)


def drumstick(cv, cx, cy, ang, scale=1.0):
    """Meat blob with a bone sticking out, rotated by ang."""
    ca, sa = math.cos(ang), math.sin(ang)
    tip = (cx + 92 * scale * ca, cy + 92 * scale * sa)
    bone(cv, (cx + 18 * scale * ca, cy + 18 * scale * sa), tip, 12 * scale)
    cv.blob(cx, cy, 44 * scale, 36 * scale, (166, 96, 44), lw=6, rot=ang)
    cv.ellipse(cx - 14 * scale, cy - 14 * scale, 16 * scale, 10 * scale,
               (206, 140, 82), rot=ang)


def wrecked_table(cv, rng):
    """Collapsed dinner table on the right; turkey skeleton on the platter."""
    # far leg still standing, near leg snapped and dangling
    cv.shape([(946, 520), (982, 514), (976, 822), (940, 822)], (104, 62, 34), 6)
    cv.shape([(812, 548), (846, 542), (838, 668), (806, 660)], (104, 62, 34), 6)
    cv.shape([(806, 660), (838, 668), (862, 736), (828, 724)], (122, 74, 40), 6)
    # tilted tabletop + apron
    cv.shape([(726, 500), (1030, 442), (1030, 500), (738, 556)], (146, 92, 50), 6)
    cv.shape([(726, 500), (1030, 442), (1030, 462), (730, 520)], (172, 114, 64), 5)
    cv.line((760, 528), (1006, 478), 4, (110, 66, 36))
    # serving platter sliding toward the edge
    cv.blob(884, 452, 148, 40, (236, 242, 248), lw=6, rot=-0.10)
    cv.ellipse(884, 450, 118, 29, (196, 220, 238), rot=-0.10)
    cv.ellipse(884, 448, 96, 22, (240, 246, 250), rot=-0.10)
    # gravy pool + drips off the platter rim
    cv.splat(838, 462, 40, GRAVY, rng, drips=3)
    # turkey skeleton: spine, rib arcs, neck bone, wishbone
    cv.line((792, 436), (972, 408), 11, INK)
    cv.line((792, 436), (972, 408), 6, BONE)
    for i in range(6):
        t = i / 5
        x = 812 + 140 * t
        y = 434 - 24 * t
        h = 34 + 30 * math.sin(math.pi * (0.15 + 0.7 * t))
        cv.arc(x, y, 17, h, math.radians(96), math.radians(268), 8, INK)
        cv.arc(x, y, 17, h, math.radians(96), math.radians(268), 4.5, BONE)
    bone(cv, (968, 408), (1012, 388), 10)          # neck sticking up
    bone(cv, (796, 440), (752, 468), 10)           # picked-clean leg bone
    cv.splat(884, 440, 26, GRAVY, rng, drips=1)    # last of the gravy on it
    # toppled green bottle pouring cranberry down the table leg
    cv.shape([(918, 540), (1010, 470), (1036, 500), (950, 576)], (34, 128, 84), 6)
    cv.blob(1004, 492, 44, 30, (44, 150, 98), lw=6, rot=-0.65)
    cv.shape([(906, 552), (934, 524), (952, 544), (924, 574)], (34, 128, 84), 5)
    cv.rrect(894, 548, 26, 26, 5, RED)
    cv.splat(902, 612, 52, CRAN, rng, drips=3)
    cv.splat(952, 700, 30, CRAN, rng, drips=2)
    # escaped food mid-air: carrots and peas
    for x, y, a in ((884, 664, 0.7), (822, 752, -0.4)):
        ca, sa = math.cos(a), math.sin(a)
        tip = (x + 44 * ca, y + 44 * sa)
        cv.shape([(x - 13 * sa, y + 13 * ca), (x + 13 * sa, y - 13 * ca), tip],
                 (240, 128, 44), 5)
        cv.line((x, y), (x - 26 * ca, y - 26 * sa - 8), 7, (52, 160, 84))
        cv.line((x, y), (x - 20 * ca + 10, y - 20 * sa + 12), 7, (52, 160, 84))
    for x, y in ((852, 716), (906, 742), (792, 812), (876, 806), (940, 652)):
        cv.blob(x, y, 10, 10, (84, 190, 96), lw=4)
        cv.circle(x - 3, y - 3, 3, (200, 245, 200))



def dog_body(cv, rng):
    """Sitting body: haunches, cream belly, one paw up in surrender."""
    # tail thumping the rug on the left, tinsel caught on it
    cv.blob(212, 856, 74, 104, FUR, lw=7, rot=0.42)
    cv.ellipse(196, 800, 30, 44, FUR_LT, rot=0.42)
    cv.star(196, 782, 17, GOLD, 4)
    cv.star(238, 902, 15, GOLD, 4)
    # haunches + torso
    cv.blob(330, 812, 128, 152, FUR, lw=7, rot=0.18)
    cv.blob(706, 812, 122, 150, FUR, lw=7, rot=-0.18)
    cv.blob(512, 756, 208, 224, FUR, lw=7)
    # cream belly
    cv.ellipse(524, 790, 128, 172, FUR_LT)
    for _ in range(26):  # belly fur strokes
        x = rng.uniform(440, 612)
        y = rng.uniform(668, 922)
        if ((x - 524) / 118) ** 2 + ((y - 790) / 162) ** 2 < 1:
            cv.line((x, y), (x + rng.uniform(-4, 4), y + 13), 3.5, (214, 186, 140))
    # evidence on the belly: gravy drip, cranberry splat, crumbs
    cv.splat(534, 758, 40, GRAVY, rng, drips=3)
    cv.splat(466, 864, 26, CRAN, rng, drips=2)
    for x, y in ((452, 716), (592, 700), (616, 852), (430, 812)):
        cv.circle(x, y, rng.uniform(4, 8), GRAVY)
    # tinsel garland dragged across the chest, stars still attached
    pts = [(352, 742), (412, 792), (456, 736), (516, 796), (570, 738),
           (624, 792), (674, 744)]
    cv.polyline(pts, 6, GOLD)
    for x, y in pts[::2]:
        cv.star(x, y, 15, GOLD, 4)
    # left front leg planted on a stolen bone
    cv.rrect(372, 700, 92, 228, 42, INK)
    cv.rrect(378, 706, 80, 216, 38, FUR)
    cv.line((418, 736), (418, 884), 4, FUR_DK)
    cv.blob(420, 938, 76, 40, FUR, lw=7)
    for dx in (-38, 0, 38):
        cv.line((420 + dx, 912), (420 + dx, 938), 5, INK)
    cv.splat(420, 930, 34, GRAVY, rng, drips=0)
    bone(cv, (452, 958), (596, 972), 12)
    # (raised right paw is drawn after the head so its pads overlap the ear)
    # collar + bell (head is drawn over the top of this)
    cv.arc(512, 618, 148, 88, math.radians(16), math.radians(164), 36, INK)
    cv.arc(512, 618, 148, 88, math.radians(16), math.radians(164), 26, RED)
    cv.blob(512, 702, 27, 27, GOLD, lw=6)
    cv.line((492, 714), (532, 714), 5, INK)
    cv.circle(512, 722, 6, INK)
    cv.circle(502, 692, 7, (255, 240, 190))



def dog_head(cv, rng):
    """The face of innocence: huge pleading eyes, evidence everywhere."""
    # long floppy ears framing the head
    cv.blob(302, 452, 82, 196, FUR_DK, lw=7, rot=0.10)
    cv.blob(722, 452, 82, 196, FUR_DK, lw=7, rot=-0.10)
    cv.ellipse(316, 470, 44, 150, (186, 128, 72), rot=0.10)
    cv.ellipse(708, 470, 44, 150, (186, 128, 72), rot=-0.10)
    cv.splat(700, 606, 24, CRAN, rng, drips=2)   # sauce on the right ear
    # head
    cv.blob(512, 424, 218, 200, FUR, lw=7)
    cv.ellipse(512, 330, 150, 92, (220, 168, 104))          # forehead light
    # worried brows, inner ends raised
    cv.line((366, 298), (478, 274), 17, (110, 70, 36))
    cv.line((658, 298), (546, 274), 17, (110, 70, 36))
    # enormous pleading eyes
    for cx in (428, 596):
        cv.blob(cx, 372, 64, 68, (255, 255, 255), lw=7)
        cv.circle(cx, 380, 34, (84, 50, 28))
        cv.circle(cx, 382, 20, (30, 18, 12))
        cv.circle(cx - 12, 364, 11, (255, 255, 255))
        cv.circle(cx + 14, 394, 6, (255, 255, 255))
        cv.arc(cx, 372, 64, 68, math.radians(196), math.radians(344), 7, INK)
    # muzzle
    cv.blob(512, 500, 118, 86, FUR_LT, lw=7)
    for _ in range(14):  # freckles
        x = rng.uniform(428, 596)
        y = rng.uniform(468, 540)
        if ((x - 512) / 104) ** 2 + ((y - 500) / 74) ** 2 < 1:
            cv.circle(x, y, rng.uniform(2.5, 5), (150, 104, 60))
    # nose
    cv.blob(512, 452, 58, 42, (52, 36, 34), lw=6)
    cv.ellipse(490, 436, 20, 11, (120, 96, 92), rot=-0.4)
    cv.line((512, 492), (512, 516), 6, INK)
    # guilty zigzag mouth with one little fang
    mouth = [(428, 528), (458, 546), (484, 526), (512, 548),
             (540, 526), (566, 546), (596, 528)]
    cv.polyline(mouth, 7, INK)
    cv.shape([(486, 534), (504, 534), (495, 562)], (255, 255, 255), 4)
    # gravy dripping off both sides of the muzzle and the chin
    cv.splat(430, 548, 34, GRAVY, rng, drips=3)
    cv.splat(594, 548, 34, GRAVY, rng, drips=3)
    cv.splat(512, 584, 26, GRAVY, rng, drips=2)
    cv.splat(388, 470, 22, GRAVY, rng, drips=1)
    # cranberry sauce smeared on the right cheek
    cv.splat(646, 462, 30, CRAN, rng, drips=2)
    cv.circle(452, 492, 7, CRAN)

    # crooked Santa hat, flopped to his left
    dome = []
    for i in range(25):
        a = math.pi - math.pi * i / 24
        dome.append((512 + 182 * math.cos(a), 252 - 158 * math.sin(a)))
    cv.shape([(376, 138), (302, 198), (356, 248)], RED, 7)   # flopped tip
    cv.shape(dome + [(694, 252), (330, 252)], RED, 7)
    shade = [(512, 96), (694, 252), (560, 252), (540, 130)]
    cv.polygon(shade, (168, 26, 38), alpha=120)
    cv.blob(500, 250, 198, 47, CREAM, lw=7, rot=-0.045)     # brim
    cv.blob(300, 198, 46, 46, CREAM, lw=7)                  # pompom
    cv.arc(300, 198, 30, 30, math.radians(30), math.radians(210), 4,
           (214, 198, 168))
    # the drumstick stuck in the hat -- Exhibit A
    drumstick(cv, 656, 172, -0.95, scale=0.92)
    cv.splat(640, 196, 20, GRAVY, rng, drips=1)



def raised_paw(cv, rng):
    """Right foreleg up in surrender, pads to camera, drawn over the ear."""
    cv.line((628, 756), (768, 640), 108, INK)
    cv.line((628, 756), (768, 640), 94, FUR)
    cv.splat(692, 706, 22, CRAN, rng, drips=2)            # sauce on the arm
    cv.blob(790, 602, 76, 84, FUR, lw=7, rot=-0.22)
    cv.blob(790, 632, 41, 37, (216, 140, 140), lw=6)      # main pad
    cv.splat(790, 628, 27, GRAVY, rng, drips=1)           # gravy on the pad
    for dx, dy in ((-48, -54), (-4, -72), (42, -56)):    # toe beans
        cv.blob(790 + dx, 602 + dy, 19, 23, (226, 158, 152), lw=5)


def foreground(cv, rng):
    """The trail of evidence: seven gravy pawprints, table to dog."""
    trail = [(972, 764, 29, 0.5), (934, 838, 32, 0.32), (876, 896, 35, 0.52),
             (822, 852, 33, 0.3), (800, 920, 38, 0.5), (716, 972, 40, 0.34),
             (648, 952, 42, 0.5)]
    assert len(trail) == 7
    for i, (x, y, s, rot) in enumerate(trail):
        # last two prints land on the red rug: lighter gravy for contrast
        col = (104, 60, 28) if i < 5 else (172, 110, 62)
        cv.pawprint(x, y, s, col, alpha=225, rot=rot)
    # broken plates, bottom right
    shards = [([(842, 884), (942, 856), (986, 902), (896, 930)], (150, 190, 222)),
              ([(946, 950), (1024, 924), (1024, 1006), (962, 1002)], (150, 190, 222)),
              ([(782, 946), (858, 930), (872, 986), (796, 1000)], (236, 242, 248))]
    for pts, stripe in shards:
        cv.shape(pts, (240, 246, 250), 6)
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        cv.arc(cx, cy + 26, 44, 30, math.radians(200), math.radians(340),
               7, stripe)
    cv.splat(906, 972, 34, CRAN, rng, drips=0)
    cv.splat(150, 976, 36, GRAVY, rng, drips=0)
    # scattered peas, crumbs, stray tinsel stars
    for _ in range(16):
        x = rng.uniform(30, 1000)
        y = rng.uniform(880, 1010)
        cv.blob(x, y, 8, 8, (84, 190, 96), lw=3)
    for _ in range(22):
        cv.circle(rng.uniform(20, 1010), rng.uniform(850, 1015),
                  rng.uniform(3, 7), rng.choice([GRAVY, GOLD, CRAN]))
    for x, y in ((252, 856), (226, 946), (700, 852)):
        cv.star(x, y, 14, GOLD, 4)


def main():
    rng = random.Random(1207)
    cv = Canvas()
    backdrop(cv, rng)
    string_lights(cv, rng)
    tree_and_gifts(cv, rng)
    wrecked_table(cv, rng)
    dog_body(cv, rng)
    dog_head(cv, rng)
    raised_paw(cv, rng)
    foreground(cv, rng)
    rgb = cv.downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        size = write_png(path, rgb)
    except OSError:
        os.makedirs("./output", exist_ok=True)
        path = "./output/entry.png"
        size = write_png(path, rgb)
    print("wrote %s (%d bytes, %dx%d)" % (path, size, OUT, OUT))


if __name__ == "__main__":
    main()
