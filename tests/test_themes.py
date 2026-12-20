# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

from conftest import make_xcursor

from cursors.themes import (
    Theme,
    default_size,
    find_themes,
    matches_theme,
    others,
    resolve,
    sample_frames,
    theme_sizes,
)


def make_theme(root: Path, theme_id: str, files: dict[str, str | None], index: str | None):
    cursors = root / theme_id / "cursors"
    cursors.mkdir(parents=True)
    for name, target in files.items():
        if target is None:
            make_xcursor(cursors / name, [(24, 24, 24, 1, 1, 0)])
        else:
            (cursors / name).symlink_to(target)
    if index is not None:
        (root / theme_id / "index.theme").write_text(index)


def by_id(root: Path):
    return {t.id: t for t in find_themes([root])}


def test_name_from_index_or_folder(tmp_path):
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Alpha\n")
    make_theme(tmp_path, "b", {"default": None}, None)
    assert [t.name for t in find_themes([tmp_path])] == ["Alpha", "b"]


def test_first_dir_wins(tmp_path):
    u, s = tmp_path / "user", tmp_path / "sys"
    make_theme(u, "x", {"default": None}, "[Icon Theme]\nName=User\n")
    make_theme(s, "x", {"default": None}, "[Icon Theme]\nName=System\n")
    assert [t.name for t in find_themes([u, s])] == ["User"]


def test_folder_without_cursors_is_not_a_theme(tmp_path):
    (tmp_path / "icons-only").mkdir()
    assert find_themes([tmp_path, tmp_path / "missing"]) == []


def test_find_themes_cache_reuses_index_and_invalidates(tmp_path):
    import os

    import cursors.themes as themes_mod

    cache = tmp_path / "cache.json"
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Alpha\n")
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]
    assert cache.exists()

    original = themes_mod._read_index_file

    def fail(*_args):
        raise AssertionError("cache was not used")

    themes_mod._read_index_file = fail
    try:
        assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]
    finally:
        themes_mod._read_index_file = original

    index = tmp_path / "a" / "index.theme"
    index.write_text("[Icon Theme]\nName=Gamma\n")
    st = index.stat()
    os.utime(index, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Gamma"]


def test_find_themes_invalidates_same_size_replacement(tmp_path):
    import os

    cache = tmp_path / "cache.json"
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Alpha\n")
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]
    index = tmp_path / "a" / "index.theme"
    st = index.stat()
    replacement = tmp_path / "a" / "index.theme.new"
    replacement.write_text("[Icon Theme]\nName=Gamma\n")
    os.utime(replacement, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(replacement, index)
    assert index.stat().st_size == st.st_size
    assert index.stat().st_mtime_ns == st.st_mtime_ns
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Gamma"]


def test_find_themes_does_not_cache_missing_index(tmp_path):
    import json

    cache = tmp_path / "cache.json"
    make_theme(tmp_path, "a", {"default": None}, None)
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["a"]
    if cache.exists():
        assert json.loads(cache.read_text()) == {}
    index = tmp_path / "a" / "index.theme"
    index.write_text("[Icon Theme]\nName=Alpha\n")
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]
    index.unlink()
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["a"]
    assert json.loads(cache.read_text()) == {}


def test_find_themes_does_not_cache_failed_index_read(tmp_path):
    import json

    import cursors.themes as themes_mod

    cache = tmp_path / "cache.json"
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Alpha\n")
    original = themes_mod._read_index_file

    def fail(*_args):
        return None

    themes_mod._read_index_file = fail
    try:
        assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["a"]
    finally:
        themes_mod._read_index_file = original
    assert not cache.exists() or json.loads(cache.read_text()) == {}
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]


def test_find_themes_sorts_ties_by_id(tmp_path):
    make_theme(tmp_path, "b", {"default": None}, "[Icon Theme]\nName=Same\n")
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Same\n")
    assert [t.id for t in find_themes([tmp_path])] == ["a", "b"]


def test_find_themes_ignores_corrupt_cache(tmp_path):
    cache = tmp_path / "cache.json"
    cache.write_text("{bad")
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nName=Alpha\n")
    assert [t.name for t in find_themes([tmp_path], cache_path=cache)] == ["Alpha"]
    assert cache.read_text().startswith("{")


def test_resolve_alias(tmp_path):
    make_theme(tmp_path, "t", {"hand2": None}, None)
    b = by_id(tmp_path)
    assert resolve(b["t"], "pointer", b).path.name == "hand2"


def test_resolve_through_inherits_chain(tmp_path):
    make_theme(tmp_path, "g", {"wait": None}, None)
    make_theme(tmp_path, "p", {"default": None}, "[Icon Theme]\nInherits=g\n")
    make_theme(tmp_path, "c", {"text": None}, "[Icon Theme]\nInherits=p\n")
    b = by_id(tmp_path)
    assert resolve(b["c"], "wait", b).theme.id == "g"


def test_inherits_cycle_and_missing_parent(tmp_path):
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nInherits=ghost, b\n")
    make_theme(tmp_path, "b", {"text": None}, "[Icon Theme]\nInherits=a\n")
    b = by_id(tmp_path)
    assert resolve(b["a"], "wait", b) is None
    assert resolve(b["a"], "text", b).theme.id == "b"


def test_resolve_revisits_shared_theme_at_shallower_depth(tmp_path):
    make_theme(tmp_path, "y", {"wait": None}, None)
    make_theme(tmp_path, "x", {"default": None}, "[Icon Theme]\nInherits=y\n")
    make_theme(tmp_path, "p9", {"default": None}, "[Icon Theme]\nInherits=x\n")
    for i in range(8, 0, -1):
        make_theme(tmp_path, f"p{i}", {"default": None}, f"[Icon Theme]\nInherits=p{i + 1}\n")
    make_theme(tmp_path, "a", {"default": None}, "[Icon Theme]\nInherits=p1, x\n")
    b = by_id(tmp_path)
    assert resolve(b["a"], "wait", b).theme.id == "y"


def test_broken_and_looping_links(tmp_path):
    make_theme(tmp_path, "t", {"default": "missing", "loop1": "loop2", "loop2": "loop1"}, None)
    b = by_id(tmp_path)
    assert resolve(b["t"], "default", b) is None
    assert others(b["t"], b) == []


def test_others_skips_aliases_of_shown(tmp_path):
    make_theme(
        tmp_path,
        "t",
        {
            "left_ptr": None,
            "default": "left_ptr",
            "e29285e634086352946a0e7090d73106": "left_ptr",
            "pirate": None,
        },
        None,
    )
    b = by_id(tmp_path)
    assert [p.name for p in others(b["t"], b)] == ["pirate"]


def test_others_hides_separate_legacy_alias_file(tmp_path):
    make_theme(tmp_path, "t", {"default": None, "left_ptr": None}, None)
    b = by_id(tmp_path)
    assert others(b["t"], b) == []


def test_theme_sizes_skips_unreadable(tmp_path):
    make_theme(tmp_path, "t", {"default": None}, None)
    (tmp_path / "t" / "cursors" / "text").write_bytes(b"junk")
    b = by_id(tmp_path)
    assert theme_sizes(b["t"], b) == [24]


def test_default_size():
    assert default_size([24, 48]) == 24
    assert default_size([24, 40]) == 40
    assert default_size([16]) == 16


def test_quoted_name_is_unquoted(tmp_path):
    make_theme(tmp_path, "q", {"default": None}, '[Icon Theme]\nName="Quoted"\nInherits="a"\n')
    (t,) = find_themes([tmp_path])
    assert (t.name, t.inherits) == ("Quoted", ("a",))


def test_unreadable_cursors_dir_gives_no_others(tmp_path, monkeypatch):
    make_theme(tmp_path, "t", {"default": None}, None)
    b = by_id(tmp_path)

    def deny(_path):
        raise PermissionError

    monkeypatch.setattr(Path, "iterdir", deny)
    assert others(b["t"], b) == []


def test_sample_frames_skips_missing_and_unreadable(tmp_path):
    make_theme(tmp_path, "t", {"default": None, "hand2": None}, None)
    (tmp_path / "t" / "cursors" / "text").write_bytes(b"junk")
    b = by_id(tmp_path)
    frames = sample_frames(b["t"], b, ["default", "text", "pointer", "wait"], 32)
    assert [f.size for f in frames] == [24, 24]


def test_index_reads_only_icon_theme_section(tmp_path):
    index = (
        "[X]\nName=Wrong\n[Icon Theme]\nName[pt]=Errado\nName = Right\n"
        "Inherits=a,b\n[Y]\nInherits=c\n"
    )
    make_theme(tmp_path, "t", {"default": None}, index)
    (t,) = find_themes([tmp_path])
    assert (t.name, t.inherits) == ("Right", ("a", "b"))


def test_index_with_bad_bytes_uses_folder(tmp_path):
    make_theme(tmp_path, "t", {"default": None}, None)
    (tmp_path / "t" / "index.theme").write_bytes(b"[Icon Theme]\nName=\xff\xfe\n")
    (t,) = find_themes([tmp_path])
    assert t.name == "t"


def test_home_icons_hidden_reads_flatpak_info(monkeypatch):
    from cursors.themes import home_icons_hidden

    monkeypatch.setattr(
        Path,
        "read_text",
        lambda _self, *args, **kwargs: "[Context]\nfilesystems=xdg-data/icons:ro;\n",
    )
    assert home_icons_hidden()

    def denied(_self, *args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(Path, "read_text", denied)
    assert not home_icons_hidden()


def test_search_dirs_follows_xdg_order(tmp_path, monkeypatch):
    from cursors.themes import search_dirs

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", f"{tmp_path / 'first'}:/opt/icons:{tmp_path / 'last'}")
    assert search_dirs() == [
        tmp_path / "home" / ".icons",
        tmp_path / "data" / "icons",
        tmp_path / "first" / "icons",
        Path("/opt/icons/icons"),
        tmp_path / "last" / "icons",
    ]


def test_home_icons_allowed_reads_sandbox_filesystems():
    from cursors.themes import home_icons_allowed

    base = "[Application]\nname=x\n\n[Context]\nfilesystems=xdg-data/icons:ro;{}\n"
    assert not home_icons_allowed(base.format(""))
    assert home_icons_allowed(base.format("~/.icons:ro;"))
    assert home_icons_allowed(base.format("home;"))
    assert home_icons_allowed(base.format("~;"))
    assert home_icons_allowed(base.format("~/;"))
    assert not home_icons_allowed(base.format("!home;"))
    assert not home_icons_allowed("[Context]\nshared=ipc;\n")
    assert home_icons_allowed(
        "[Context]\nfilesystems=xdg-data/icons:ro;\nfilesystems=~/.icons:ro;\n"
    )
    assert not home_icons_allowed(
        "[Context]\nfilesystems=xdg-data/icons:ro;\n[Environment]\nfilesystems=home;\n"
    )


def _theme(theme_id: str, name: str) -> Theme:
    return Theme(theme_id, name, Path("cursors"), ())


def test_matches_theme_fuzzy_subsequence():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("Win-White", white)
    assert matches_theme("Win-White", _theme("Win11OS-White", "Windows 11 White"))
    assert matches_theme("winwhite", white)
    assert matches_theme("w10w", white)
    assert matches_theme("WIN10OS-WHITE", white)
    assert matches_theme("white", _theme("x", "WhiteSur"))


def test_matches_theme_by_name_or_id():
    by_name = _theme("x", "Catppuccin Mocha")
    assert matches_theme("catmocha", by_name)
    assert not matches_theme("catmocha", _theme("CatppuccinX", "Other"))


def test_matches_theme_terms_are_anded():
    white = _theme("Win11OS-White", "Windows 11 White")
    assert matches_theme("win white", white)
    assert matches_theme("11 white", white)
    assert not matches_theme("win black", white)


def test_matches_theme_empty_and_out_of_order():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("", white)
    assert matches_theme("   ", white)
    assert not matches_theme("etihw", white)
    assert not matches_theme("win-black", white)
    assert not matches_theme("zzzz", white)
    # O hífen da consulta precisa existir, em ordem, em algum campo:
    # casa pelo id "Win10OS-White", não casa só pelo nome "Windows 10 White".
    assert matches_theme("win-white", _theme("Win10OS-White", "Windows 10 White"))
    assert not matches_theme("win-white", _theme("x", "Windows 10 White"))
