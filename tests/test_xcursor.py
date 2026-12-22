# SPDX-License-Identifier: GPL-3.0-or-later

import struct

import pytest
from conftest import make_xcursor

from cursors.xcursor import Frame, frames_for_size, read_frames, read_sizes, scaled, sizes


def test_reads_frames_and_hotspot(tmp_path):
    p = make_xcursor(tmp_path / "pointer", [(24, 24, 24, 5, 2, 0), (32, 32, 32, 7, 3, 0)])
    fr = read_frames(p)
    assert [(f.size, f.xhot, f.yhot) for f in fr] == [(24, 5, 2), (32, 7, 3)]


def test_sizes_unique_sorted(tmp_path):
    p = make_xcursor(
        tmp_path / "w", [(48, 48, 48, 0, 0, 50), (24, 24, 24, 0, 0, 50), (48, 48, 48, 0, 0, 50)]
    )
    assert sizes(read_frames(p)) == [24, 48]


def test_frames_for_size_closest_and_tie_takes_larger(tmp_path):
    fr = read_frames(make_xcursor(tmp_path / "x", [(24, 24, 24, 0, 0, 0), (48, 48, 48, 0, 0, 0)]))
    assert {f.size for f in frames_for_size(fr, 30)} == {24}
    assert {f.size for f in frames_for_size(fr, 36)} == {48}


def test_animation_frames_keep_order(tmp_path):
    fr = read_frames(make_xcursor(tmp_path / "a", [(32, 32, 32, 0, 0, 40), (32, 32, 32, 0, 0, 60)]))
    assert [f.delay for f in frames_for_size(fr, 32)] == [40, 60]


def test_not_xcursor_raises(tmp_path):
    (tmp_path / "bad").write_bytes(b"nope")
    with pytest.raises(ValueError):
        read_frames(tmp_path / "bad")


def test_no_images_raises(tmp_path):
    with pytest.raises(ValueError):
        read_frames(make_xcursor(tmp_path / "e", []))


def test_oversized_header_or_toc_raises(tmp_path):
    for header_size, ntoc in [(0xFFFFFFFF, 1), (16, 10**9)]:
        p = tmp_path / f"bad-{header_size}-{ntoc}"
        p.write_bytes(b"Xcur" + struct.pack("<III", header_size, 0x10000, ntoc))
        with pytest.raises(ValueError):
            read_frames(p)


def test_zero_nominal_size_raises(tmp_path):
    p = make_xcursor(tmp_path / "z", [(0, 24, 24, 0, 0, 0)])
    with pytest.raises(ValueError):
        read_sizes(p)
    with pytest.raises(ValueError):
        read_frames(p)


def test_toc_size_mismatch_raises(tmp_path):
    p = make_xcursor(tmp_path / "m", [(24, 24, 24, 0, 0, 0)])
    data = bytearray(p.read_bytes())
    struct.pack_into("<I", data, 20, 48)
    p.write_bytes(data)
    with pytest.raises(ValueError):
        read_frames(p)


def test_toc_truncated_raises(tmp_path):
    p = make_xcursor(tmp_path / "toc", [(24, 24, 24, 0, 0, 0)])
    p.write_bytes(p.read_bytes()[:20])
    with pytest.raises(ValueError):
        read_frames(p)


def test_bad_chunk_and_dimensions_raise(tmp_path):
    p = make_xcursor(tmp_path / "type", [(24, 24, 24, 0, 0, 0)])
    data = bytearray(p.read_bytes())
    struct.pack_into("<I", data, 32, 0)
    p.write_bytes(data)
    with pytest.raises(ValueError):
        read_frames(p)

    with pytest.raises(ValueError):
        read_frames(make_xcursor(tmp_path / "zero-width", [(24, 0, 24, 0, 0, 0)]))


def test_truncated_raises(tmp_path):
    p = make_xcursor(tmp_path / "t", [(24, 24, 24, 0, 0, 0)])
    p.write_bytes(p.read_bytes()[:-10])
    with pytest.raises(ValueError):
        read_frames(p)


def test_hotspot_outside_image_raises(tmp_path):
    with pytest.raises(ValueError):
        read_frames(make_xcursor(tmp_path / "h", [(24, 24, 24, 30, 0, 0)]))


def test_hotspot_on_edge_is_clamped(tmp_path):
    (f,) = read_frames(make_xcursor(tmp_path / "e", [(24, 24, 24, 24, 24, 0)]))
    assert (f.xhot, f.yhot) == (23, 23)


def test_read_sizes_from_header_only(tmp_path):
    p = make_xcursor(tmp_path / "s", [(48, 48, 48, 0, 0, 0), (24, 24, 24, 0, 0, 0)])
    assert read_sizes(p) == [24, 48]


def test_read_frames_for_one_size(tmp_path):
    p = make_xcursor(
        tmp_path / "r", [(24, 24, 24, 0, 0, 10), (48, 48, 48, 0, 0, 10), (48, 48, 48, 0, 0, 20)]
    )
    assert [(f.size, f.delay) for f in read_frames(p, 40)] == [(48, 10), (48, 20)]
    assert [f.size for f in read_frames(p, 8)] == [24]


def test_scaled_size():
    f = Frame(24, 24, 30, 10, 3, 0, b"")
    assert scaled(f, 48) == (48, 60, 20, 6)
    assert scaled(f, 24) == (24, 30, 10, 3)


def test_scaled_hotspot_stays_inside_image():
    frame = Frame(24, 24, 24, 23, 23, 0, bytes(24 * 24 * 4))
    w, h, x, y = scaled(frame, 8)
    assert (w, h) == (8, 8)
    assert x < w and y < h


def test_to_texture_resamples_to_scaled_size():
    from gi.repository import Gdk

    from cursors.xcursor import to_texture

    frame = Frame(24, 24, 12, 0, 0, 0, bytes(24 * 12 * 4))
    texture = to_texture(frame, 48)
    assert (texture.get_width(), texture.get_height()) == (48, 24)
    assert texture.get_format() == Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED


def test_scaled_falls_back_for_broken_tiny_nominal_size():
    frame = Frame(1, 48, 48, 0, 0, 0, bytes(48 * 48 * 4))
    assert scaled(frame, 32) == (32, 32, 0, 0)


def test_scaled_keeps_nominal_size_of_oversized_images():
    assert scaled(Frame(24, 50, 50, 0, 0, 0, b""), 24) == (50, 50, 0, 0)
    assert scaled(Frame(24, 96, 96, 0, 0, 0, b""), 48) == (192, 192, 0, 0)


def test_to_texture_scales_when_native_dimensions_exceed_selected_size():
    from cursors.xcursor import to_texture

    frame = Frame(1, 48, 48, 0, 0, 0, bytes(48 * 48 * 4))
    texture = to_texture(frame, 32)
    assert (texture.get_width(), texture.get_height()) == (32, 32)
