"""Print the named entries of a hashed requirements file, hashes included.

The service's lock holds its runtime only. CI installs the test runner beside it
from entries the repository already locks, so that install is hashed as well.
A name the file does not lock is an error, never a silent omission.
"""

import re
import sys


def subset(text: str, names: list[str]) -> str:
    wanted = {re.sub(r"[-_.]+", "-", name).lower() for name in names}
    blocks, current = {}, None
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", line)
        if match:
            current = re.sub(r"[-_.]+", "-", match.group(1)).lower()
            blocks[current] = []
        elif not line.startswith(" "):
            current = None
        if current and not line.lstrip().startswith("#"):
            blocks[current].append(line)
    missing = sorted(wanted - blocks.keys())
    if missing:
        raise SystemExit("not locked: " + ", ".join(missing))
    return "".join("\n".join(blocks[name]).rstrip(" \\") + "\n" for name in sorted(wanted))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as handle:
        sys.stdout.write(subset(handle.read(), sys.argv[2:]))
