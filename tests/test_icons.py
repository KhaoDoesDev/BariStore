"""Pictures: shrinking icons and screenshots, Xcode's CgBI PNGs read back
(straight alpha from premultiplied), custom icons checked."""

import io
import os
import struct
import sys
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402,F401  (a scratch home)
from PIL import Image

from baristore import icons


def png(img):
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def crush(img):
    """An Xcode-style CgBI PNG, made from a plain one: its filtered rows with
    red and blue swapped, deflated without zlib's wrapper, behind a CgBI
    chunk."""
    plain = png(img)
    at, ihdr, data = 8, None, b""
    while at < len(plain):
        n = struct.unpack_from(">I", plain, at)[0]
        kind = plain[at + 4:at + 8]
        if kind == b"IHDR":
            ihdr = plain[at:at + 12 + n]
        elif kind == b"IDAT":
            data += plain[at + 8:at + 8 + n]
        at += 12 + n
    rows = bytearray(zlib.decompress(data))
    stride = img.width * 4 + 1
    for y in range(img.height):
        for x in range(img.width):
            p = y * stride + 1 + x * 4
            rows[p], rows[p + 2] = rows[p + 2], rows[p]
    c = zlib.compressobj(6, zlib.DEFLATED, -15)
    raw = c.compress(bytes(rows)) + c.flush()
    chunk = lambda k, b: struct.pack(">I", len(b)) + k + b + b"\0" * 4
    return plain[:8] + chunk(b"CgBI", b"\x50\0\x20\2") + ihdr + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


class Icons(unittest.TestCase):
    def test_big_png_is_shrunk_and_small_one_kept(self):
        result, small = icons.shrink(png(Image.new("RGBA", (512, 512), (20, 60, 200, 255))), icons.ICON)
        self.assertEqual(result, "smaller")
        self.assertEqual(icons.kind(small), "image/png")
        self.assertEqual(Image.open(io.BytesIO(small)).size, (icons.ICON, icons.ICON))
        self.assertEqual(icons.shrink(png(Image.new("RGBA", (64, 64))), icons.ICON)[0], "fits")
        self.assertEqual(icons.shrink(b"not an image", icons.ICON)[0], "unreadable")

    def test_apple_crushed_icons_are_read(self):
        img = Image.frombytes("RGBA", (180, 180), bytes(v for y in range(180) for x in range(180)
                                                         for v in ((x * 7) % 256, (y * 3) % 256, (x ^ y) % 256, 255)))
        crushed = crush(img)
        self.assertTrue(icons.crushed(crushed))
        with self.assertRaises(Exception):
            Image.open(io.BytesIO(crushed)).load()
        self.assertEqual(icons.uncrush(crushed).convert("RGBA").tobytes(), img.tobytes())
        # Premultiplied alpha comes back straight.
        half = Image.new("RGBA", (4, 1), (100, 50, 200, 128))
        stored = Image.new("RGBA", (4, 1), tuple(v * 128 // 255 for v in (100, 50, 200)) + (128,))
        back = icons.uncrush(crush(stored))
        got, want = back.convert("RGBA").tobytes(), half.tobytes()
        self.assertTrue(all(abs(x - y) <= 2 for x, y in zip(got, want)), (got, want))
        # Small enough already, but still made a plain PNG.
        result, small = icons.shrink(crushed, icons.ICON)
        self.assertEqual(result, "smaller")
        self.assertEqual(Image.open(io.BytesIO(small)).width, icons.ICON)
        result, small = icons.shrink(crush(half), icons.ICON)
        self.assertEqual((result, Image.open(io.BytesIO(small)).width), ("smaller", 4))

    def test_screenshot_becomes_a_small_jpeg(self):
        result, small = icons.shrink(png(Image.new("RGB", (1290, 2796), (240, 240, 245))), 640)
        self.assertEqual((result, icons.kind(small)), ("smaller", "image/jpeg"))
        self.assertEqual(Image.open(io.BytesIO(small)).size, (295, 640))

    def test_custom_icons(self):
        name = icons.save_custom_icon(png(Image.new("RGB", (512, 512), (1, 2, 3))))
        self.assertEqual(len(name), 28)
        self.assertTrue(icons.custom_icon(name))
        self.assertIsNone(icons.custom_icon("../x.png"))
        with self.assertRaises(ValueError):
            icons.save_custom_icon(b"<svg>")


if __name__ == "__main__":
    unittest.main()
