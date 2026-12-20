# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

from cursors.themes import Theme, compile_query, find_theme, matches_query, matches_theme


def _theme(theme_id: str, name: str) -> Theme:
    return Theme(theme_id, name, Path("cursors"), ())


def test_negation_terms_and_literal_hyphen_search():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("-White", white)
    assert matches_theme("-White !retrosmart", white)
    assert not matches_theme(
        "-White !retrosmart", _theme("retrosmart-xcursor-white", "Retrosmart WHITE")
    )
    assert not matches_theme("!white", white)
    assert matches_theme("win !black", white)
    assert matches_theme("-", white)
    assert matches_theme("!", _theme("x", "Plain"))


def test_only_explicit_slash_terms_are_regex():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("/^win.*white$/", white)
    assert not matches_theme("^win.*white$", white)
    assert matches_theme("/w.n/", white)
    assert not matches_theme("!/^win/", white)


def test_invalid_regex_falls_back_to_fuzzy_inner_text():
    assert matches_theme("/[/", _theme("x", "a[b"))
    assert matches_theme("/(/", _theme("x", "a(b"))
    assert matches_theme("winwhite", _theme("Win10OS-White", "Windows 10 White"))


def test_compiled_query_reuses_term_matcher():
    query = compile_query("-White !retrosmart")
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_query(query, white)
    assert not matches_query(compile_query("!retrosmart"), _theme("Retrosmart", "Retrosmart"))


def test_find_theme_by_id_or_display_name_casefold():
    themes = [_theme("Adwaita", "Adwaita"), _theme("Bibata", "Bibata Modern")]
    assert find_theme(themes, "adwaita").id == "Adwaita"
    assert find_theme(themes, "bibata modern").id == "Bibata"
    assert find_theme(themes, "missing") is None
