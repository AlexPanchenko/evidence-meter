"""Compare a screenshot with a fixed baseline, pixel by pixel; standard library only (m07-l06).

    python tools/pixel_diff/pixel_diff.py BASELINE CURRENT \
        [--threshold PCT] [--tolerance N] [--diff OUT]

A pixel differs when any RGBA channel differs by more than `--tolerance` (font anti-aliasing noise).
Exit 0 when the share of differing pixels is at or below `--threshold` percent, 1 above it or when
the sizes differ, 2 on a usage error. The baseline is only read: `--diff` refuses to write over it.
Reads 8-bit, non-interlaced RGB or RGBA PNG, which is what Chromium's screenshots are.
"""

import argparse
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {2: 3, 6: 4}  # PNG colour type -> channels: RGB, RGBA
MARK = (255, 0, 0, 255)


@dataclass(frozen=True)
class Image:
    width: int
    height: int
    rgba: bytes  # width * height * 4

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        i = (y * self.width + x) * 4
        r, g, b, a = self.rgba[i : i + 4]
        return (r, g, b, a)


@dataclass(frozen=True)
class Result:
    differing: int
    total: int
    box: tuple[int, int, int, int] | None  # x0, y0, x1, y1, inclusive
    size_mismatch: tuple[tuple[int, int], tuple[int, int]] | None = None

    @property
    def ratio(self) -> float:
        return self.differing / self.total if self.total else 0.0


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_png(path: Path) -> Image:
    data = Path(path).read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(f"{path}: not a PNG")
    pos, idat, header = len(PNG_SIGNATURE), bytearray(), None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        tag, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    if header is None:
        raise ValueError(f"{path}: no IHDR chunk")
    width, height, depth, color_type, _, _, interlace = header
    if depth != 8 or color_type not in CHANNELS or interlace:
        raise ValueError(f"{path}: only 8-bit non-interlaced RGB or RGBA PNG is supported")
    bpp = CHANNELS[color_type]
    stride = width * bpp
    raw = zlib.decompress(bytes(idat))
    prev = bytearray(stride)
    rgba = bytearray()
    for y in range(height):
        start = y * (stride + 1)
        kind, row = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                row[i] = (row[i] + a) % 256
            elif kind == 2:
                row[i] = (row[i] + b) % 256
            elif kind == 3:
                row[i] = (row[i] + (a + b) // 2) % 256
            elif kind == 4:
                row[i] = (row[i] + _paeth(a, b, c)) % 256
            elif kind != 0:
                raise ValueError(f"{path}: unknown row filter {kind}")
        if bpp == 4:
            rgba += row
        else:
            for x in range(width):
                rgba += row[x * 3 : x * 3 + 3] + b"\xff"
        prev = row
    return Image(width, height, bytes(rgba))


def write_png(path: Path, image: Image) -> None:
    raw = bytearray()
    for y in range(image.height):
        raw.append(0)
        raw += image.rgba[y * image.width * 4 : (y + 1) * image.width * 4]

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    ihdr = struct.pack(">IIBBBBB", image.width, image.height, 8, 6, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        PNG_SIGNATURE
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw)))
        + chunk(b"IEND", b"")
    )


def _diff(baseline: Image, current: Image, tolerance: int) -> tuple[Result, Image]:
    if (baseline.width, baseline.height) != (current.width, current.height):
        sizes = ((baseline.width, baseline.height), (current.width, current.height))
        total = max(baseline.width * baseline.height, current.width * current.height)
        return Result(total, total, None, sizes), current
    marked = bytearray()
    differing, xs, ys = 0, [], []
    for i in range(0, len(baseline.rgba), 4):
        old, new = baseline.rgba[i : i + 4], current.rgba[i : i + 4]
        if any(abs(o - n) > tolerance for o, n in zip(old, new, strict=True)):
            differing += 1
            xs.append((i // 4) % baseline.width)
            ys.append((i // 4) // baseline.width)
            marked += bytes(MARK)
        else:
            # unchanged pixels faded to a light grey so the red marks stand out
            marked += bytes((255 - (255 - new[0]) // 4,) * 3 + (255,))
    box = (min(xs), min(ys), max(xs), max(ys)) if differing else None
    result = Result(differing, baseline.width * baseline.height, box)
    return result, Image(baseline.width, baseline.height, bytes(marked))


def compare(baseline: Path, current: Path, *, tolerance: int = 8) -> Result:
    return _diff(read_png(baseline), read_png(current), tolerance)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--threshold", type=float, default=0.5, help="percent, default 0.5")
    parser.add_argument("--tolerance", type=int, default=8, help="per channel, default 8")
    parser.add_argument("--diff", type=Path, help="write a diff image here")
    args = parser.parse_args(argv)
    if args.diff and args.diff.resolve() == args.baseline.resolve():
        print("refused: --diff would overwrite the baseline", file=sys.stderr)
        return 2
    result, marked = _diff(read_png(args.baseline), read_png(args.current), args.tolerance)
    if args.diff:
        write_png(args.diff, marked)
    percent = result.ratio * 100
    if result.size_mismatch:
        (bw, bh), (cw, ch) = result.size_mismatch
        print(f"size: baseline {bw}x{bh}, current {cw}x{ch} FAIL")
        return 1
    passed = percent <= args.threshold
    verdict = "PASS" if passed else "FAIL"
    print(
        f"diff pixels: {result.differing}/{result.total} = {percent:.2f}% "
        f"(threshold {args.threshold:.2f}%) {verdict}"
    )
    if result.box:
        x0, y0, x1, y1 = result.box
        print(f"box x {x0}..{x1}, y {y0}..{y1}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
