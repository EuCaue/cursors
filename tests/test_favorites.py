# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.favorites import default_favorites_path, load_favorites, save_favorites


def test_save_and_load_favorites_round_trip(tmp_path):
    path = tmp_path / "cursors" / "favorites.json"
    saved = save_favorites(["Win11OS-White", "Adwaita", "Win11OS-White"], path)
    assert saved == path
    assert load_favorites(path) == {"Win11OS-White", "Adwaita"}


def test_missing_and_corrupt_favorites_return_empty(tmp_path):
    path = tmp_path / "favorites.json"
    assert load_favorites(path) == set()
    path.write_text("{bad")
    assert load_favorites(path) == set()
    path.write_text('["Adwaita", 3, null, ""]')
    assert load_favorites(path) == {"Adwaita"}


def test_default_favorites_path_respects_xdg_config_home(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "cfg")}
    assert default_favorites_path(env=env, home=tmp_path) == (
        tmp_path / "cfg" / "cursors" / "favorites.json"
    )
    assert default_favorites_path(env={}, home=tmp_path) == (
        tmp_path / ".config" / "cursors" / "favorites.json"
    )
