# SPDX-License-Identifier: GPL-3.0-or-later

import time
from pathlib import Path

from cursors.themes import (
    Theme,
    compile_query,
    find_theme,
    matches_query,
    matches_theme,
    search_themes,
)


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


def test_find_theme_prefers_id_over_display_name():
    themes = [_theme("Bibata-Copy", "Bibata"), _theme("bibata", "Lower"), _theme("Bibata", "Real")]
    assert find_theme(themes, "Bibata").name == "Real"
    assert find_theme(themes, "BIBATA").name == "Lower"


def test_search_themes_stops_slow_regex():
    themes = [_theme("a" * 40, "a" * 40), _theme("Bibata", "Bibata")]
    assert search_themes(compile_query("/^bib/"), themes) == {"Bibata"}
    assert search_themes(compile_query("bib"), themes) == {"Bibata"}
    start = time.monotonic()
    assert search_themes(compile_query("/(.+)+!/"), themes, timeout=0.1) == set()
    assert time.monotonic() - start < 2


def test_invalid_regex_reports_its_error():
    assert [term.error for term in compile_query("/a+/ plain /[/")][:2] == ["", ""]
    assert compile_query("/[/")[0].error
