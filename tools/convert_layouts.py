#!/usr/bin/env python3
"""Convert the original Windows ``Layouts.ini`` into UTF-8.

The original file mixes several Windows codepages: every layout line is
encoded with the codepage of its language. This script decodes each line
with the right codepage and writes a single UTF-8 file.

Usage: convert_layouts.py <original Layouts.ini> <output layouts.ini>
"""

import importlib.util
import re
import sys
from pathlib import Path

# The codepage table is shared with the app (src/core/codepages.py).
_spec = importlib.util.spec_from_file_location(
    "codepages", Path(__file__).resolve().parent.parent / "src" / "core" / "codepages.py"
)
_codepages = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_codepages)
codepage_for = _codepages.codepage_for

# "00000409=en,us,English,..." (optionally commented out with ";" or "-")
LAYOUT_LINE = re.compile(rb"^[;\-]?[0-9a-fA-F]{8}=([^,]+),")
SECTION_LINE = re.compile(rb"^\[([^\]]+)\]")


def convert(raw: bytes) -> str:
    lines = []
    section_language = None

    for line in raw.splitlines():
        if match := SECTION_LINE.match(line):
            section_language = match.group(1).decode("ascii")
            language = section_language
        elif match := LAYOUT_LINE.match(line):
            language = match.group(1).decode("ascii")
        else:
            language = section_language or ""

        lines.append(line.decode(codepage_for(language), errors="replace"))

    return "\n".join(lines) + "\n"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 1

    source, target = map(Path, sys.argv[1:])
    target.write_text(convert(source.read_bytes()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
