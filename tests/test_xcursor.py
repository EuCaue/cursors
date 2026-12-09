# SPDX-License-Identifier: GPL-3.0-or-later

import pytest
from conftest import make_xcursor

from cursors.xcursor import frames_for_size, read_frames, sizes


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


def test_truncated_raises(tmp_path):
    p = make_xcursor(tmp_path / "t", [(24, 24, 24, 0, 0, 0)])
    p.write_bytes(p.read_bytes()[:-10])
    with pytest.raises(ValueError):
        read_frames(p)
