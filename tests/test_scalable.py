# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
import shutil
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import make_xcursor

from cursors import scalable
from cursors.scalable import (
    Format,
    Status,
    ThemeSvgs,
    draw,
    draw_all,
    draw_shape,
    shape_names,
    size_hint,
    subtitle,
    theme_status,
)
from cursors.themes import Theme

XMLNS = 'xmlns="http://www.w3.org/2000/svg"'
VECTOR = f'<svg {XMLNS} width="32" height="32"><rect width="32" height="32" fill="#f00"/></svg>'
WRAPPED = (
    f'<svg {XMLNS} width="32" height="32"><rect width="1" height="1"/>'
    '<image width="32" height="32" href="data:image/png;base64,AAAA"/></svg>'
)
UNSIZED = f'<svg {XMLNS} viewBox="0 0 32 32"><rect width="32" height="32" fill="#f00"/></svg>'


def entry(filename="a.svg", **extra):
    return {"filename": filename, "hotspot_x": 4, "hotspot_y": 4, "nominal_size": 24, **extra}


def desktop_shape(theme_dir: Path, name: str, frames=None, svg=VECTOR) -> Path:
    folder = theme_dir / "cursors_scalable" / name
    folder.mkdir(parents=True)
    frames = [entry()] if frames is None else frames
    text = frames if isinstance(frames, str) else json.dumps(frames)
    (folder / "metadata.json").write_text(text)
    for filename in ("a.svg", "b.svg"):
        (folder / filename).write_text(svg)
    return folder


HYPR_META = "hotspot_x = 0.25\nhotspot_y = 0.5\ndefine_override = arrow\ndefine_size = 0, a.svg\n"


def hypr_shape(theme_dir: Path, name: str, meta=HYPR_META, files=None, meta_name="meta.hl"):
    folder = theme_dir / "hyprcursors"
    folder.mkdir(parents=True, exist_ok=True)
    (theme_dir / "manifest.hl").write_text("name = X\ncursors_directory = hyprcursors # here\n")
    with zipfile.ZipFile(folder / f"{name}.hlc", "w") as archive:
        archive.writestr(meta_name, meta)
        for filename, text in (files or {"a.svg": VECTOR}).items():
            archive.writestr(filename, text)


def desktop(theme_dir: Path, *names: str):
    return ThemeSvgs(theme_dir).shape(Format.DESKTOP, names or ("default",))


def hyprland(theme_dir: Path, *names: str):
    return ThemeSvgs(theme_dir).shape(Format.HYPRLAND, names or ("default",))


def test_desktop_shape(tmp_path):
    desktop_shape(tmp_path, "default")
    shape = desktop(tmp_path)
    assert shape is not None and len(shape) == 1
    frame = draw(shape[0], 48)
    assert (frame.size, frame.width, frame.height) == (48, 64, 64)
    assert (frame.xhot, frame.yhot, frame.vector) == (8, 8, True)
    centre = (32 * 64 + 32) * 4
    assert frame.pixels[centre : centre + 4] == b"\x00\x00\xff\xff"


def test_alias_symlink(tmp_path):
    desktop_shape(tmp_path, "default")
    (tmp_path / "cursors_scalable" / "arrow").symlink_to("default")
    assert desktop(tmp_path, "arrow") is not None


def test_second_name_is_used(tmp_path):
    desktop_shape(tmp_path, "default")
    assert desktop(tmp_path, "left_ptr", "default") is not None
    assert desktop(tmp_path, "left_ptr") is None


def test_animation_keeps_order_and_delays(tmp_path):
    desktop_shape(tmp_path, "wait", [entry(delay=30), entry("b.svg", delay=40)])
    shape = desktop(tmp_path, "wait")
    assert shape is not None
    assert [f.delay for f in shape] == [30, 40]
    assert draw(shape[1], 24).delay == 40


def test_wrapped_bitmap_is_not_vector(tmp_path):
    desktop_shape(tmp_path, "default", svg=WRAPPED)
    assert desktop(tmp_path) is None
    folder = desktop_shape(tmp_path, "wait", [entry(delay=30), entry("b.svg", delay=30)])
    (folder / "b.svg").write_text(WRAPPED)
    assert desktop(tmp_path, "wait") is None


@pytest.mark.parametrize(
    "metadata",
    [
        "{}",
        "[]",
        "[1]",
        "not json",
        '[{"filename": "a.svg"}]',
        '[{"nominal_size": 24}]',
        *(
            '[{"filename": "a.svg", "nominal_size": %s}]' % value
            for value in ("0", "-1", "true", '"24"', "NaN", "null", "1e999", "1" + "0" * 400)
        ),
        '[{"filename": "a.svg", "nominal_size": 24, "hotspot_x": "4"}]',
        '[{"filename": 3, "nominal_size": 24}]',
        "[" * 100_000,
    ],
)
def test_bad_metadata_is_not_vector(tmp_path, metadata):
    desktop_shape(tmp_path, "default", metadata)
    assert desktop(tmp_path) is None


@pytest.mark.parametrize("filename", ["../x.svg", "/etc/passwd", "..", "a\0.svg", ""])
def test_unsafe_names(tmp_path, filename):
    desktop_shape(tmp_path, "default", [entry(filename)])
    (tmp_path / "cursors_scalable" / "x.svg").write_text(VECTOR)
    assert desktop(tmp_path) is None


def test_fifo_does_not_hang(tmp_path):
    folder = desktop_shape(tmp_path, "default")
    (folder / "a.svg").unlink()
    os.mkfifo(folder / "a.svg")
    assert desktop(tmp_path) is None


def test_oversized_svg(tmp_path, monkeypatch):
    desktop_shape(tmp_path, "default")
    hypr_shape(tmp_path, "default")
    monkeypatch.setattr(scalable, "MAX_SVG_BYTES", 10)
    assert desktop(tmp_path) is None
    assert hyprland(tmp_path) is None


def test_svg_without_size(tmp_path):
    desktop_shape(tmp_path, "default", svg=UNSIZED)
    hypr_shape(tmp_path, "default", files={"a.svg": UNSIZED})
    assert desktop(tmp_path) is None
    shape = hyprland(tmp_path)
    assert shape is not None
    frame = draw(shape[0], 64)
    centre = (32 * 64 + 32) * 4
    assert frame.pixels[centre : centre + 4] == b"\x00\x00\xff\xff"


def test_hyprcursor(tmp_path):
    hypr_shape(tmp_path, "default")
    shape = hyprland(tmp_path, "arrow")
    assert shape is not None and shape == hyprland(tmp_path, "default")
    frame = draw(shape[0], 64)
    assert (frame.width, frame.height, frame.xhot, frame.yhot) == (64, 64, 16, 32)


def test_hyprcursor_file_name_wins_over_override(tmp_path):
    hypr_shape(tmp_path, "aaa", "define_override = default\ndefine_size = 0, a.svg, 7\n")
    hypr_shape(tmp_path, "default", "define_size = 0, a.svg, 9\n")
    shape = hyprland(tmp_path)
    assert shape is not None and shape[0].delay == 9


def test_hyprcursor_toml_and_comments(tmp_path):
    animated = HYPR_META.replace("a.svg", "a.svg, 30") + "define_size = 0, b.svg, 40\n"
    files = {"a.svg": VECTOR, "b.svg": VECTOR}
    hypr_shape(tmp_path / "plain", "default", animated, files)
    commented = (
        "# comment\n\n  hotspot_x=0.25 # x\nhotspot_y  =  0.5\n define_override = arrow # y\n"
        "define_size=0,a.svg,30\ndefine_size = 0 ,  b.svg , 40 # z\n"
    )
    hypr_shape(tmp_path / "comments", "default", commented, files)
    toml = (
        "[General]\nhotspot_x = 0.25\nhotspot_y = 0.5\ndefine_override = 'arrow ; top'\n"
        "define_size = '0,a.svg,30 ; 0,b.svg,40'\n"
    )
    hypr_shape(tmp_path / "toml", "default", toml, files, "meta.toml")
    (tmp_path / "toml" / "manifest.hl").unlink()
    (tmp_path / "toml" / "manifest.toml").write_text(
        "[General]\ncursors_directory = 'hyprcursors'\n"
    )
    plain = hyprland(tmp_path / "plain", "arrow")
    assert plain is not None and [f.delay for f in plain] == [30, 40]
    assert hyprland(tmp_path / "comments", "arrow") == plain
    assert hyprland(tmp_path / "toml", "arrow") == plain
    assert hyprland(tmp_path / "toml", "top") == plain


def test_hyprcursor_png_is_not_vector(tmp_path):
    hypr_shape(tmp_path, "default", "define_size = 32, a.png\n", {"a.png": "x"})
    assert hyprland(tmp_path) is None


def test_hyprcursor_unsafe_directory(tmp_path):
    hypr_shape(tmp_path / "other", "default")
    (tmp_path / "theme").mkdir()
    (tmp_path / "theme" / "manifest.hl").write_text("cursors_directory = ../other/hyprcursors\n")
    assert hyprland(tmp_path / "theme") is None


def test_bad_zip(tmp_path):
    hypr_shape(tmp_path, "default")
    (tmp_path / "hyprcursors" / "text.hlc").write_text("not a zip")
    assert hyprland(tmp_path, "text") is None
    assert hyprland(tmp_path) is not None


def test_svg_deleted_after_listing(tmp_path):
    folder = desktop_shape(tmp_path, "default")
    hypr_shape(tmp_path, "default")
    svgs = ThemeSvgs(tmp_path)
    assert svgs.shape(Format.HYPRLAND, ["default"]) is not None
    (folder / "a.svg").unlink()
    shutil.rmtree(tmp_path / "hyprcursors")
    assert svgs.shape(Format.DESKTOP, ["default"]) is None
    assert svgs.shape(Format.HYPRLAND, ["default"]) is None


def test_draw_too_large(tmp_path):
    hypr_shape(tmp_path, "default")
    shape = hyprland(tmp_path)
    assert shape is not None
    with pytest.raises(ValueError):
        draw(shape[0], 4097)


def test_unavailable(tmp_path, monkeypatch):
    desktop_shape(tmp_path, "default")
    monkeypatch.setattr(scalable, "AVAILABLE", False)
    assert desktop(tmp_path) is None


def test_extreme_numbers_do_not_overflow(tmp_path):
    desktop_shape(tmp_path, "default", [entry(nominal_size=5e-324)])
    desktop_shape(tmp_path, "wait", [entry(delay=10**12, hotspot_x=1e308)])
    tiny, wait = desktop(tmp_path), desktop(tmp_path, "wait")
    assert tiny is not None and wait is not None
    with pytest.raises(ValueError):
        draw(tiny[0], 32)
    frame = draw(wait[0], 256)
    assert frame.xhot == frame.width - 1
    assert frame.delay == scalable.MAX_DELAY


def scalable_theme(root: Path, theme_id: str, cursors: dict[str, str], inherits=()) -> Theme:
    """A theme whose Xcursor files each have an SVG version."""
    for name, svg in cursors.items():
        make_xcursor(root / theme_id / "cursors" / name, [(24, 24, 24, 1, 1, 0)])
        if svg:
            desktop_shape(root / theme_id, name, svg=svg)
    return Theme(theme_id, theme_id, root / theme_id / "cursors", tuple(inherits))


def status_of(theme: Theme, *parents: Theme):
    by_id = {t.id: t for t in (theme, *parents)}
    return theme_status(theme, by_id, ThemeSvgs(theme.cursors_dir.parent))


def test_status_scalable(tmp_path):
    theme = scalable_theme(tmp_path, "a", {"default": VECTOR, "wait": VECTOR})
    assert status_of(theme) == {
        Format.DESKTOP: Status.SCALABLE,
        Format.HYPRLAND: Status.BITMAP,
    }


def test_status_partly(tmp_path):
    theme = scalable_theme(tmp_path, "a", {"default": VECTOR, "wait": WRAPPED})
    assert status_of(theme)[Format.DESKTOP] is Status.PARTLY


def test_status_bitmap(tmp_path):
    wrapped = scalable_theme(tmp_path, "a", {"default": WRAPPED, "wait": ""})
    assert status_of(wrapped)[Format.DESKTOP] is Status.BITMAP
    unnamed = scalable_theme(tmp_path, "b", {"pencil": VECTOR})
    assert status_of(unnamed)[Format.DESKTOP] is Status.BITMAP


def test_status_ignores_inherited_and_other_cursors(tmp_path):
    parent = scalable_theme(tmp_path, "parent", {"wait": WRAPPED})
    theme = scalable_theme(tmp_path, "a", {"default": VECTOR, "pencil": WRAPPED}, ["parent"])
    assert status_of(theme, parent)[Format.DESKTOP] is Status.SCALABLE


def test_status_per_format(tmp_path):
    theme = scalable_theme(tmp_path, "a", {"default": VECTOR, "wait": WRAPPED})
    hypr_shape(tmp_path / "a", "default")
    hypr_shape(tmp_path / "a", "wait")
    status = status_of(theme)
    assert status == {Format.DESKTOP: Status.PARTLY, Format.HYPRLAND: Status.SCALABLE}
    assert subtitle(status) == "Scalable"
    assert size_hint(status, 96, False) == "Sharp at any size on Hyprland"


def test_shape_names(tmp_path):
    cursors = tmp_path / "cursors"
    make_xcursor(cursors / "real", [(24, 24, 24, 1, 1, 0)])
    (cursors / "arrow").symlink_to("real")
    assert shape_names(cursors / "arrow", "default") == [
        "arrow",
        "default",
        "left_ptr",
        "top_left_arrow",
        "real",
    ]


@pytest.mark.parametrize(
    ("desktop_status", "hypr_status", "home", "expected"),
    [
        (2, 0, False, "Sharp at any size on GNOME 51 and Plasma 6.2 or later"),
        (2, 0, True, "Sharp at any size on Plasma 6.2 or later"),
        (0, 2, False, "Sharp at any size on Hyprland"),
        (0, 2, True, "Sharp at any size on Hyprland"),
        (2, 2, False, "Sharp at any size on GNOME 51, Plasma 6.2 or later, and Hyprland"),
        (2, 2, True, "Sharp at any size on Plasma 6.2 or later and Hyprland"),
        (1, 0, False, "Some cursors are sharp at any size on GNOME 51 and Plasma 6.2 or later"),
        (0, 0, False, "Largest image: 96 px. Larger sizes are blurry"),
    ],
)
def test_size_hint(desktop_status, hypr_status, home, expected):
    status = {Format.DESKTOP: Status(desktop_status), Format.HYPRLAND: Status(hypr_status)}
    assert size_hint(status, 96, home) == expected


def test_text_without_status():
    assert size_hint({}, 96, False) == "Largest image: 96 px. Larger sizes are blurry"
    assert size_hint({}, None, False) == ""
    assert subtitle({}) == ""
    assert subtitle({Format.DESKTOP: Status.PARTLY}) == "Partly Scalable"


def a_shape(theme_dir: Path, name: str, frames=None):
    desktop_shape(theme_dir, name, frames)
    shape = desktop(theme_dir, name)
    assert shape is not None
    return shape


def test_draw_shape_scale(tmp_path):
    frames = draw_shape(a_shape(tmp_path, "default"), 32, 2)
    assert [f.size for f in frames] == [64]


def test_draw_shape_animation_cap(tmp_path, monkeypatch):
    animated = a_shape(tmp_path, "wait", [entry(delay=30), entry("b.svg", delay=30)])
    assert [f.size for f in draw_shape(animated, 32, 2)] == [64, 64]
    monkeypatch.setattr(scalable, "MAX_ANIMATION_BYTES", 20_000)
    assert [f.size for f in draw_shape(animated, 32, 2)] == [32, 32]
    monkeypatch.setattr(scalable, "MAX_ANIMATION_BYTES", 1)
    assert [f.size for f in draw_shape(a_shape(tmp_path, "default"), 32, 2)] == [64]
    with pytest.raises(ValueError):
        draw_shape(animated, 32, 2)


def test_draw_all_stops_when_cancelled(tmp_path):
    shape = a_shape(tmp_path, "default")
    answers = iter([True, False, True])
    drawn = draw_all([(Path("a"), shape), (Path("b"), shape)], 32, 1, lambda: next(answers))
    assert [path for path, _frames in drawn] == [Path("a")]


def test_draw_all_skips_broken_shape(tmp_path, capsys):
    shape = a_shape(tmp_path, "default")
    broken = (replace(shape[0], data=b"nope"),)
    drawn = draw_all([(Path("a"), broken), (Path("b"), shape)], 32, 1, lambda: True)
    assert [path for path, _frames in drawn] == [Path("b")]
    assert "cursors: a: " in capsys.readouterr().err


@pytest.mark.parametrize("general", ["1", "'x'", "[1]"])
def test_hyprcursor_toml_with_wrong_types(tmp_path, general):
    manifest = tmp_path / "manifest" / "manifest.toml"
    manifest.parent.mkdir()
    manifest.write_text(f"General = {general}\n")
    assert hyprland(tmp_path / "manifest") is None
    hypr_shape(tmp_path / "meta", "default", f"General = {general}\n", meta_name="meta.toml")
    assert hyprland(tmp_path / "meta") is None


def test_draw_all_skips_extreme_animation(tmp_path):
    tiny = [entry(delay=30, nominal_size=1e-200)] * 2
    broken = a_shape(tmp_path, "wait", tiny)
    shape = a_shape(tmp_path, "default")
    drawn = draw_all([(Path("a"), broken), (Path("b"), shape)], 32, 1, lambda: True)
    assert [path for path, _frames in drawn] == [Path("b")]
