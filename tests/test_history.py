# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.history import LIMIT, load_history, record, save_history


def test_record_dedupes_caps_and_round_trips(tmp_path):
    path = tmp_path / "cursors" / "history.json"
    history = load_history(path)
    assert history == {"applied": [], "viewed": [], "searches": []}
    record(history, "applied", ["Adwaita", 24, 100])
    record(history, "applied", ["Adwaita", 32, 200])
    record(history, "applied", ["Adwaita", 24, 300])
    assert history["applied"] == [["Adwaita", 24, 300], ["Adwaita", 32, 200]]
    for n in range(LIMIT + 5):
        record(history, "viewed", f"theme{n}")
    record(history, "viewed", "theme3")
    assert len(history["viewed"]) == LIMIT
    assert history["viewed"][0] == "theme3"
    assert history["viewed"].count("theme3") == 1
    save_history(history, path)
    assert load_history(path) == history


def test_corrupt_history_is_dropped(tmp_path):
    path = tmp_path / "history.json"
    path.write_text("{bad")
    assert load_history(path)["viewed"] == []
    path.write_text('{"applied": [["A", 24, 1], ["A", "24", 1], "x"], "viewed": ["A", 3, ""]}')
    assert load_history(path) == {"applied": [["A", 24, 1]], "viewed": ["A"], "searches": []}
