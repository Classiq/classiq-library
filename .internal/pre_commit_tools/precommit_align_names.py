#!/usr/bin/env python3
"""Align the hook names in .pre-commit-config.yaml.

Every hook name starts with a word like `format`, `validate` or `forbid`. This
pads that word so the rest of every name starts in the same column, two spaces
after the longest first word:
    name: format    end of file
    name: validate  json

It edits only the `name:` lines, with a regex. A YAML library would reformat
the rest of the file.
"""

import re
import sys

from _common import PROJECT_ROOT, report

CONFIG_FILE = PROJECT_ROOT / ".pre-commit-config.yaml"
# spaces between the longest first word and the rest of its name
GAP = 2

# `name: <first word> <rest of the name>`
# spaces, not `\s`, which would also match a newline
_NAME_LINE = re.compile("^( *name:) +(\\S+) +(\\S.*)$", re.MULTILINE)


class Config:
    # if True, the hook does nothing (safety switch)
    IS_DISABLED: bool = False
    # if True, rewrite the file; if False, only report it
    SHOULD_AUTO_FIX: bool = True


def main(auto_fix: bool) -> bool:
    text = CONFIG_FILE.read_text()
    aligned = align_names(text)
    if aligned == text:
        return True

    report(
        str(CONFIG_FILE.relative_to(PROJECT_ROOT)),
        "aligned the hook names" if auto_fix else "the hook names aren't aligned",
        fixed=auto_fix,
    )
    if auto_fix:
        CONFIG_FILE.write_text(aligned)
    return False


def align_names(text: str) -> str:
    width = max(len(match[2]) for match in _NAME_LINE.finditer(text)) + GAP
    return _NAME_LINE.sub(
        lambda match: f"{match[1]} {match[2]:<{width}}{match[3]}", text
    )


if __name__ == "__main__":
    if not Config.IS_DISABLED:
        sys.exit(not main(Config.SHOULD_AUTO_FIX))
