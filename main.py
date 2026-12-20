"""Draw Santa's reindeer asleep on the job, with no words at all.

A tiny raster painter in pure standard library: ellipses, polygons
and thick strokes laid onto an RGB canvas, then written out as a
PNG.  The joke has to read at a glance, so the staging is big and
simple -- a reindeer sprawled in the snow with its eyes shut, one
rein still clipped to the waiting sleigh and the other strap
slipped loose into a curl beside an undone buckle, a Santa hat
sliding over one antler, and soft breath puffs instead of any
written snore.  The sleigh sits loaded and patient behind it,
lantern lit, while the moon and the pines keep the night quiet.
"""

import math
import os
import struct
import zlib
from pathlib import Path

WIDTH = 1024
HEIGHT = 768


class Canvas:
    """An RGB pixel buffer with a few friendly shape tools."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.pixels = bytearray(width * height * 3)

    def set_pixel(self, x, y, colour):
        if 0 <= x < self.width and 0 <= y < self.height:
            at = (y * self.width + x) * 3
            self.pixels[at:at + 3] = bytes(colour)

    def blend_pixel(self, x, y, colour, alpha):
        if 0 <= x < self.width and 0 <= y < self.height:
            at = (y * self.width + x) * 3
            for channel in range(3):
                old = self.pixels[at + channel]
                self.pixels[at + channel] = int(
                    old + (colour[channel] - old) * alpha
                )

    def vertical_gradient(self, top, bottom, y_end=None):
        stop = self.height if y_end is None else y_end
        for y in range(stop):
            t = y / max(1, stop - 1)
            colour = tuple(
                int(top[c] + (bottom[c] - top[c]) * t) for c in range(3)
            )
            row = bytes(colour) * self.width
            start = y * self.width * 3
            self.pixels[start:start + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, colour, alpha=1.0):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            span = 1.0 - ((y - cy) / ry) ** 2
            if span < 0:
                continue
            half = rx * math.sqrt(span)
            for x in range(int(cx - half), int(cx + half) + 1):
                if alpha >= 1.0:
                    self.set_pixel(x, y, colour)
                else:
                    self.blend_pixel(x, y, colour, alpha)

    def circle(self, cx, cy, radius, colour, alpha=1.0):
        self.ellipse(cx, cy, radius, radius, colour, alpha)

    def polygon(self, points, colour):
        ys = [p[1] for p in points]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            crossings = []
            for i, (x1, y1) in enumerate(points):
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    crossings.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                for x in range(int(crossings[i]), int(crossings[i + 1]) + 1):
                    self.set_pixel(x, y, colour)

    def thick_line(self, start, end, width, colour):
        x1, y1 = start
        x2, y2 = end
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1)))
        for step in range(steps + 1):
            t = step / steps
            self.circle(
                x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, colour
            )

    def curve(self, points, width, colour):
        """A smooth stroke through points, Catmull-Rom style."""
        padded = [points[0]] + list(points) + [points[-1]]
        for i in range(1, len(padded) - 2):
            p0, p1, p2, p3 = padded[i - 1:i + 3]
            for step in range(25):
                t = step / 25
                t2, t3 = t * t, t * t * t
                x = 0.5 * (
                    2 * p1[0]
                    + (-p0[0] + p2[0]) * t
                    + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                    + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
                )
                y = 0.5 * (
                    2 * p1[1]
                    + (-p0[1] + p2[1]) * t
                    + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                    + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
                )
                self.circle(x, y, width / 2, colour)

    def rounded_box(self, x, y, w, h, radius, colour):
        self.polygon(
            [(x + radius, y), (x + w - radius, y),
             (x + w, y + radius), (x + w, y + h - radius),
             (x + w - radius, y + h), (x + radius, y + h),
             (x, y + h - radius), (x, y + radius)],
            colour,
        )
        for cx, cy in ((x + radius, y + radius), (x + w - radius, y + radius),
                       (x + radius, y + h - radius),
                       (x + w - radius, y + h - radius)):
            self.circle(cx, cy, radius, colour)

    def ring(self, cx, cy, radius, width, colour):
        steps = max(24, int(radius * 6))
        for step in range(steps + 1):
            angle = 2 * math.pi * step / steps
            self.circle(
                cx + radius * math.cos(angle),
                cy + radius * math.sin(angle),
                width / 2,
                colour,
            )

    def to_png(self):
        def chunk(kind, data):
            body = kind + data
            return (
                struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
            )

        raw = bytearray()
        stride = self.width * 3
        for y in range(self.height):
            raw.append(0)
            raw += self.pixels[y * stride:(y + 1) * stride]
        header = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b"")
        )


# Palette: deep night blues, warm sleigh reds, soft snow.
SKY_TOP = (16, 24, 64)
SKY_LOW = (58, 74, 128)
SNOW = (238, 244, 252)
SNOW_SHADE = (196, 212, 238)
PINE = (24, 72, 58)
PINE_DARK = (16, 54, 46)
TRUNK = (92, 60, 38)
FUR = (146, 96, 58)
FUR_DARK = (112, 70, 40)
FUR_LIGHT = (222, 190, 150)
ANTLER = (196, 158, 104)
RED = (196, 34, 44)
RED_DARK = (148, 24, 36)
GOLD = (238, 184, 64)
CREAM = (252, 244, 222)
MOON = (250, 240, 196)


def pine(canvas, x, base, height):
    canvas.polygon(
        [(x - 8, base), (x + 8, base), (x + 5, base - height * 0.18),
         (x - 5, base - height * 0.18)],
        TRUNK,
    )
    for tier in range(3):
        width = height * (0.42 - tier * 0.09)
        bottom = base - height * (0.12 + tier * 0.26)
        top = bottom - height * 0.42
        canvas.polygon(
            [(x - width / 2, bottom), (x + width / 2, bottom), (x, top)],
            PINE if tier % 2 == 0 else PINE_DARK,
        )
        # A dusting of snow along each tier's shoulders.
        canvas.thick_line((x - width / 2 + 6, bottom - 4),
                          (x - width / 5, bottom - height * 0.13),
                          7, SNOW)
        canvas.thick_line((x + width / 2 - 6, bottom - 4),
                          (x + width / 5, bottom - height * 0.13),
                          7, SNOW)


def gift(canvas, x, y, w, h, body, ribbon):
    canvas.rounded_box(x, y, w, h, 8, body)
    canvas.rounded_box(x + w / 2 - 7, y, 14, h, 4, ribbon)
    canvas.rounded_box(x, y + h / 2 - 6, w, 12, 4, ribbon)
    canvas.ring(x + w / 2 - 14, y - 8, 13, 7, ribbon)
    canvas.ring(x + w / 2 + 14, y - 8, 13, 7, ribbon)


def draw_scene():
    canvas = Canvas(WIDTH, HEIGHT)
    canvas.vertical_gradient(SKY_TOP, SKY_LOW, 560)

    # Stars, placed by a fixed scatter so every run matches.
    seed = 20261224
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % WIDTH
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 430
        radius = 1.6 if seed % 5 else 2.8
        canvas.circle(x, y, radius, (255, 250, 220), 0.9)

    # Crescent moon with a soft halo, top left.
    canvas.circle(140, 118, 86, MOON, 0.16)
    canvas.circle(140, 118, 58, MOON)
    canvas.circle(172, 100, 50, (30, 40, 92))

    # Snowfield: a far ridge, then the near ground the gag sits on.
    canvas.ellipse(240, 640, 620, 150, SNOW_SHADE)
    canvas.ellipse(820, 660, 560, 160, (214, 226, 246))
    canvas.ellipse(512, 800, 760, 250, SNOW)

    pine(canvas, 66, 560, 300)
    pine(canvas, 150, 580, 210)
    pine(canvas, 952, 575, 280)
    pine(canvas, 884, 590, 185)

    # --- The waiting sleigh, right of frame, loaded and patient. ---
    # Runners first, curling up at the front.
    canvas.curve([(650, 636), (790, 648), (920, 640), (962, 606), (946, 578)],
                 10, GOLD)
    canvas.curve([(664, 612), (800, 622), (918, 614)], 7, (196, 148, 52))
    canvas.thick_line((706, 612), (700, 640), 9, GOLD)
    canvas.thick_line((884, 610), (892, 638), 9, GOLD)
    # Hull: a deep red boat shape with a cream trim line.
    canvas.polygon(
        [(648, 520), (700, 586), (760, 612), (880, 612),
         (934, 574), (950, 512), (916, 492), (700, 492), (662, 500)],
        RED,
    )
    canvas.curve([(656, 512), (760, 496), (880, 498), (944, 514)], 14, CREAM)
    canvas.curve([(676, 552), (790, 574), (916, 548)], 8, RED_DARK)
    canvas.circle(712, 548, 10, GOLD)
    canvas.circle(806, 562, 10, GOLD)
    canvas.circle(896, 546, 10, GOLD)
    # The gift pile riding in the back.
    gift(canvas, 700, 420, 96, 78, (42, 128, 92), GOLD)
    gift(canvas, 796, 398, 110, 96, (64, 92, 178), (240, 120, 140))
    gift(canvas, 742, 344, 84, 70, (232, 150, 48), RED)
    canvas.ellipse(884, 452, 52, 62, (150, 52, 66))  # Santa's sack
    canvas.curve([(848, 408), (884, 392), (918, 410)], 12, (120, 38, 52))
    # A lit lantern on the sleigh's front post: somebody is waiting.
    canvas.thick_line((946, 512), (958, 452), 8, (70, 48, 30))
    canvas.circle(960, 432, 44, (255, 206, 96), 0.30)
    canvas.rounded_box(942, 408, 36, 46, 8, (70, 48, 30))
    canvas.rounded_box(948, 414, 24, 34, 6, (255, 214, 110))
    canvas.circle(960, 431, 8, (255, 246, 200))

    # --- The reindeer, sprawled asleep centre-left. ---
    # Shadow it melts into.
    canvas.ellipse(420, 648, 300, 42, SNOW_SHADE, 0.85)
    # Folded legs tucked under and kicked out behind.
    canvas.ellipse(300, 622, 96, 30, FUR_DARK)
    canvas.ellipse(548, 626, 104, 32, FUR_DARK)
    canvas.ellipse(232, 630, 34, 18, (70, 46, 30))   # front hoof
    canvas.ellipse(630, 634, 36, 18, (70, 46, 30))   # back hoof
    # Body and pale belly.
    canvas.ellipse(428, 548, 224, 104, FUR)
    canvas.ellipse(442, 584, 176, 66, FUR_LIGHT)
    canvas.ellipse(612, 500, 30, 24, CREAM)          # tail puff
    # Neck sinking toward the snow, head resting low.
    canvas.polygon([(300, 470), (372, 520), (330, 600), (238, 560)], FUR)
    canvas.ellipse(252, 512, 104, 78, FUR)
    canvas.ellipse(176, 544, 62, 42, FUR_LIGHT)      # muzzle
    canvas.circle(128, 536, 20, RED)                 # the famous nose
    canvas.circle(121, 529, 6, (255, 170, 170))
    # One ear flopped flat, the other still half listening.
    canvas.ellipse(316, 452, 44, 18, FUR_DARK)
    canvas.ellipse(316, 452, 28, 10, (226, 168, 150))
    canvas.ellipse(238, 440, 18, 40, FUR_DARK)
    canvas.ellipse(238, 442, 10, 26, (226, 168, 150))
    # Antlers: one upright, one tipped with the slipped Santa hat.
    for base_x, lean in ((282, 26), (330, 58)):
        canvas.curve(
            [(base_x, 452), (base_x + lean * 0.4, 392),
             (base_x + lean, 336)], 13, ANTLER)
        canvas.curve(
            [(base_x + lean * 0.35, 400), (base_x + lean * 0.35 - 38, 362),
             (base_x + lean * 0.35 - 52, 326)], 9, ANTLER)
        canvas.curve(
            [(base_x + lean * 0.7, 362), (base_x + lean * 0.7 + 34, 330),
             (base_x + lean * 0.7 + 44, 298)], 9, ANTLER)
    # Santa hat sliding down over the nearer antler.
    canvas.polygon([(300, 452), (392, 420), (438, 352), (356, 392),
                    (318, 420)], RED)
    canvas.curve([(296, 458), (348, 434), (398, 424)], 22, CREAM)
    canvas.circle(442, 348, 24, CREAM)
    # Shut eye: one contented curve, plus a sleepy cheek.
    canvas.curve([(206, 500), (232, 514), (260, 502)], 8, (58, 36, 24))
    canvas.circle(214, 534, 18, (238, 150, 130), 0.55)
    # Breath puffs drifting from the muzzle: sleep, no letters.
    for cx, cy, r, a in ((104, 492, 13, 0.8), (82, 458, 18, 0.62),
                         (68, 418, 23, 0.45)):
        canvas.circle(cx, cy, r, (255, 255, 255), a)

    # --- The half-on harness: the heart of the gag. ---
    # Collar band around the neck, bells still on it.
    canvas.curve([(300, 472), (338, 528), (330, 592)], 26, RED)
    canvas.curve([(300, 472), (338, 528), (330, 592)], 8, RED_DARK)
    for cx, cy in ((322, 506), (338, 544), (334, 580)):
        canvas.circle(cx, cy, 13, GOLD)
        canvas.circle(cx - 4, cy - 4, 4, (255, 240, 190))
    # Chest strap buckled on, running back along the body.
    canvas.curve([(336, 540), (452, 512), (574, 528)], 20, RED)
    for cx, cy in ((404, 524), (478, 516), (546, 524)):
        canvas.circle(cx, cy, 12, GOLD)
        canvas.circle(cx - 4, cy - 4, 4, (255, 240, 190))
    # One rein still clipped: collar to sleigh, held in a slack arc.
    canvas.curve([(344, 498), (478, 428), (618, 458), (692, 512)],
                 10, (96, 56, 30))
    canvas.ring(692, 514, 13, 7, GOLD)
    # The other strap never got fastened: it spills off the shoulder,
    # curls in the snow, and ends at an open buckle going nowhere.
    canvas.curve([(352, 566), (420, 624), (512, 650), (586, 628),
                  (612, 664), (560, 692), (500, 680)], 13, RED)
    canvas.ring(486, 676, 20, 9, GOLD)
    canvas.thick_line((486, 676), (508, 660), 7, GOLD)  # loose buckle pin
    canvas.circle(612, 664, 11, GOLD)

    # Falling snow over everything, gentle and wordless.
    seed = 1225
    for _ in range(220):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % WIDTH
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % HEIGHT
        canvas.circle(x, y, 2.4 if seed % 4 else 3.6, (255, 255, 255), 0.85)

    return canvas


def main():
    canvas = draw_scene()
    png = canvas.to_png()
    if len(png) > 1024 * 1024:
        raise ValueError(f"picture is {len(png)} bytes, over the 1 MiB gate")
    folder = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    target = Path(folder) / "entry.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(png)
    print(f"wrote {WIDTH}x{HEIGHT} picture, {len(png)} bytes, to {target}")


if __name__ == "__main__":
    main()
