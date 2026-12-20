# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.onboarding import default_welcome_path, mark_welcome_seen, welcome_seen


def test_welcome_flag_round_trip(tmp_path):
    path = tmp_path / "config" / "cursors" / "welcome"
    assert not welcome_seen(path)
    assert mark_welcome_seen(path) == path
    assert welcome_seen(path)


def test_welcome_path_follows_xdg_config_home(tmp_path):
    path = default_welcome_path({"XDG_CONFIG_HOME": str(tmp_path / "cfg")}, tmp_path)
    assert path == tmp_path / "cfg" / "cursors" / "welcome"
    path = default_welcome_path({}, tmp_path)
    assert path == tmp_path / ".config" / "cursors" / "welcome"
