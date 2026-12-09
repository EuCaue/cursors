# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.names import ALIASES, LABELS, SECTIONS


def test_every_section_name_has_label():
    assert all(n in LABELS for _, names in SECTIONS for n in names)


def test_no_legacy_name_maps_to_two_cursors():
    seen = [a for al in ALIASES.values() for a in al]
    assert len(seen) == len(set(seen))


def test_aliases_never_cross_roles():
    assert "hand1" not in ALIASES["pointer"]
    assert "left_ptr" not in ALIASES.get("copy", [])
    assert "cross" not in ALIASES.get("zoom-in", [])


def test_section_count():
    assert sum(len(n) for _, n in SECTIONS) == 34
