"""Integrity manifest for the Experiment 005E archive.

Usage: manifest.py ARCHIVE_DIR            write ARCHIVE_DIR/MANIFEST.sha256
       manifest.py ARCHIVE_DIR --check    verify every listed file

One line per file: "<sha256>  <bytes>  <path relative to ARCHIVE_DIR>".
For a .gz file a second line "<sha256 of the decompressed bytes>  -  <path>!"
records the content hash, so a re-compressed copy can still be matched with
the uncompressed report a run wrote. __pycache__ and the manifest itself are
excluded.
"""
import gzip
import hashlib
from pathlib import Path
import sys

NAME = "MANIFEST.sha256"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def entries(root):
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if rel == NAME or "__pycache__" in path.parts:
            continue
        data = path.read_bytes()
        yield "%s  %d  %s" % (digest(data), len(data), rel)
        if rel.endswith(".gz"):
            yield "%s  -  %s!" % (digest(gzip.decompress(data)), rel)


def main(root, check=False):
    root = Path(root)
    lines = list(entries(root))
    if check:
        expected = (root / NAME).read_text().splitlines()
        missing = sorted(set(expected) - set(lines))
        extra = sorted(set(lines) - set(expected))
        for line in missing:
            print("MISMATCH-OR-MISSING", line)
        for line in extra:
            print("UNLISTED", line)
        print("CHECK %s files=%d" % ("ok" if not missing and not extra else "FAILED", len(expected)))
        return 0 if not missing and not extra else 1
    (root / NAME).write_text("\n".join(lines) + "\n")
    print("MANIFEST %s lines=%d" % (root / NAME, len(lines)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--check" in sys.argv[2:]))
