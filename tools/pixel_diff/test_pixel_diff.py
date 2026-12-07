"""Tests for the pixel diff behind `make ui-check` (m07-l06).

Every image is built here by a small PNG writer that is independent of the code under test, so a
decoder bug cannot pass by agreeing with itself. Expected counts are computed by hand in comments.
"""

import struct
import zlib
from pathlib import Path

import pytest
from pixel_diff import compare, main, read_png

WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)
RED = (255, 0, 0, 255)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _filter_row(kind: int, row: bytes, prev: bytes, bpp: int) -> bytes:
    out = bytearray()
    for i, x in enumerate(row):
        a = row[i - bpp] if i >= bpp else 0
        b = prev[i]
        c = prev[i - bpp] if i >= bpp else 0
        pred = [0, a, b, (a + b) // 2, _paeth(a, b, c)][kind]
        out.append((x - pred) % 256)
    return bytes(out)


def write_png(path: Path, pixels: list[list[tuple[int, ...]]], *, filter_kind: int = 0) -> Path:
    """Write 8-bit RGB (3-tuples) or RGBA (4-tuples) pixels, every row with one filter type."""
    channels = len(pixels[0][0])
    color_type = {3: 2, 4: 6}[channels]
    height, width = len(pixels), len(pixels[0])
    raw = bytearray()
    prev = bytes(width * channels)
    for row in pixels:
        data = bytes(v for px in row for v in px)
        raw.append(filter_kind)
        raw += _filter_row(filter_kind, data, prev, channels)
        prev = data

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw)))
        + chunk(b"IEND", b"")
    )
    return path


def grid(width: int, height: int, fill: tuple[int, ...] = WHITE) -> list[list[tuple[int, ...]]]:
    return [[fill] * width for _ in range(height)]


def test_identical_images_have_no_differing_pixels(tmp_path: Path) -> None:
    a = write_png(tmp_path / "a.png", grid(4, 4))
    b = write_png(tmp_path / "b.png", grid(4, 4))
    result = compare(a, b)
    assert (result.differing, result.total, result.ratio) == (0, 16, 0.0)
    assert result.box is None


def test_counts_changed_pixels_and_names_where_they_are(tmp_path: Path) -> None:
    current = grid(4, 4)
    current[1][2] = BLACK  # (x=2, y=1)
    current[3][0] = BLACK  # (x=0, y=3)
    a = write_png(tmp_path / "a.png", grid(4, 4))
    b = write_png(tmp_path / "b.png", current)
    result = compare(a, b)
    # 2 of 4*4=16 pixels differ: 2/16 = 0.125
    assert (result.differing, result.total, result.ratio) == (2, 16, 0.125)
    # bounding box (x0, y0, x1, y1), inclusive: x from 0 to 2, y from 1 to 3
    assert result.box == (0, 1, 2, 3)


def test_a_channel_change_within_tolerance_is_noise(tmp_path: Path) -> None:
    current = grid(2, 2)
    current[0][0] = (250, 255, 255, 255)  # |255-250| = 5 <= tolerance 8
    current[1][1] = (255, 240, 255, 255)  # |255-240| = 15 > tolerance 8
    a = write_png(tmp_path / "a.png", grid(2, 2))
    b = write_png(tmp_path / "b.png", current)
    assert compare(a, b, tolerance=8).differing == 1


def test_different_sizes_fail_as_a_full_mismatch(tmp_path: Path) -> None:
    a = write_png(tmp_path / "a.png", grid(4, 4))
    b = write_png(tmp_path / "b.png", grid(4, 5))
    result = compare(a, b)
    assert result.size_mismatch == ((4, 4), (4, 5))
    assert result.ratio == 1.0


def test_rgb_and_opaque_rgba_of_the_same_picture_are_equal(tmp_path: Path) -> None:
    rgba = grid(3, 2)
    rgba[0][1] = RED
    rgb = [[px[:3] for px in row] for row in rgba]
    a = write_png(tmp_path / "a.png", rgba)
    b = write_png(tmp_path / "b.png", rgb)
    assert compare(a, b).differing == 0


@pytest.mark.parametrize("filter_kind", [0, 1, 2, 3, 4], ids=["none", "sub", "up", "avg", "paeth"])
def test_every_png_row_filter_decodes_to_the_same_pixels(tmp_path: Path, filter_kind: int) -> None:
    pixels = [
        [(10, 20, 30, 255), (200, 100, 50, 255), (0, 0, 0, 128)],
        [(255, 255, 255, 255), (12, 34, 56, 78), (90, 180, 45, 255)],
        [(1, 2, 3, 4), (250, 5, 128, 255), (64, 64, 64, 64)],
    ]
    image = read_png(write_png(tmp_path / "f.png", pixels, filter_kind=filter_kind))
    assert (image.width, image.height) == (3, 3)
    assert image.pixel(1, 2) == (250, 5, 128, 255)
    assert image.pixel(2, 1) == (90, 180, 45, 255)


def test_cli_fails_above_the_threshold_and_writes_a_diff_image(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    current = grid(4, 4)
    current[0][0] = BLACK  # 1/16 = 6.25 %
    a = write_png(tmp_path / "a.png", grid(4, 4))
    b = write_png(tmp_path / "b.png", current)
    diff = tmp_path / "out" / "diff.png"
    code = main([str(a), str(b), "--threshold", "0.5", "--diff", str(diff)])
    out = capsys.readouterr().out
    assert code == 1
    assert "diff pixels: 1/16 = 6.25% (threshold 0.50%) FAIL" in out
    assert "box x 0..0, y 0..0" in out
    marked = read_png(diff)
    assert (marked.width, marked.height) == (4, 4)
    assert marked.pixel(0, 0) == RED


def test_cli_passes_at_or_below_the_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    current = grid(4, 4)
    current[0][0] = BLACK  # 1/16 = 6.25 %
    a = write_png(tmp_path / "a.png", grid(4, 4))
    b = write_png(tmp_path / "b.png", current)
    assert main([str(a), str(b), "--threshold", "6.25"]) == 0
    assert "PASS" in capsys.readouterr().out


def test_cli_never_writes_to_the_baseline(tmp_path: Path) -> None:
    a = write_png(tmp_path / "a.png", grid(2, 2))
    b = write_png(tmp_path / "b.png", grid(2, 2, BLACK))
    before = a.read_bytes()
    main([str(a), str(b), "--diff", str(a)])
    assert a.read_bytes() == before
