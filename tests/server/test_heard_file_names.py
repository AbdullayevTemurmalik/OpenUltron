"""A file name said aloud is a file name, not two words (issue #237)."""

import pytest

from ultron.server import ultron_brain


@pytest.mark.parametrize(
    ("heard", "fixed"),
    [
        ("go to config dot ts", "go to config.ts"),
        ("go to CONFIG PERIOD TS", "go to CONFIG.TS"),
        ("open main dot py", "open main.py"),
        ("the dot com bubble", "the dot com bubble"),
    ],
)
def test_a_file_name_said_aloud_names_a_file(heard: str, fixed: str) -> None:
    # "config dot ts" names nothing on screen, so nothing can be clicked.
    assert ultron_brain._fix_heard(heard) == fixed
