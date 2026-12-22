# SPDX-License-Identifier: GPL-3.0-or-later

import re

from cursors.welcome import TIPS


def test_tips_follow_writing_rules():
    assert len(TIPS) == 4
    for _icon, title, body in TIPS:
        assert title and not body.endswith(".")
        assert not re.search(r"\byou\b", body, re.IGNORECASE)
