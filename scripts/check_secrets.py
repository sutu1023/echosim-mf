"""Scan tracked text files for accidentally committed access credentials."""
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE " + r"KEY-----"),
    re.compile(r"gh[pousr]_[A-Za-z\d]{36,}"),
    re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{25,}"),
    re.compile(r"AKIA[A-Z0-9]{16}"),
)
BINARY_EXTENSIONS = {".pdf", ".png", ".jpg", ".gz"}


def scan_tracked_files() -> list[str]:
    findings = []
    paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    for name in paths:
        path = Path(name)
        if not name or not path.is_file() or path.suffix.lower() in BINARY_EXTENSIONS:
            continue
        try:
            lines = path.read_text().splitlines()
        except UnicodeDecodeError:
            continue
        for index, line in enumerate(lines, 1):
            if any(pattern.search(line) for pattern in PATTERNS):
                findings.append(f"{name}:{index}")
    return findings


if __name__ == "__main__":
    hits = scan_tracked_files()
    print("Secret scan:", ", ".join(hits) if hits else "no matching credentials.")
    sys.exit(bool(hits))
