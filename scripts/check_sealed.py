"""Registration guard: the held-out set stays out of this repository, and the registered files keep their hashes.

    python scripts/check_sealed.py            # CI and local
    python scripts/check_sealed.py --verify   # also checks the sealed file beside the repo, when it exists (local)

Checks:
1. No file in the tree looks like held-out cases (a name containing "heldout" with a data extension).
2. Every file in eval/pins.sha256 has the pinned SHA-256 (the pre-registration, the dev cases, the held-out hash).
3. With --verify: ../stage18-guest-memory-sealed/heldout.jsonl matches eval/heldout.sha256.
Prints only names and verdicts, never case text.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEALED = ROOT.parent / "stage18-guest-memory-sealed" / "heldout.jsonl"
DATA_SUFFIXES = {".jsonl", ".json", ".csv", ".txt", ".toml", ".yaml", ".yml"}
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_files(root: Path) -> list[Path]:
    out = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]  # pruned, so .venv is never walked
        out += [Path(folder) / name for name in files]
    return out


def heldout_like(root: Path) -> list[str]:
    allowed = {"eval/heldout.sha256"}
    found = []
    for path in tree_files(root):
        rel = path.relative_to(root).as_posix()
        if "heldout" in path.name.lower() and path.suffix in DATA_SUFFIXES and rel not in allowed:
            found.append(rel)
    return found


def read_pins(path: Path) -> dict[str, str]:
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            digest, name = line.split(maxsplit=1)
            pins[name] = digest
    return pins


def problems(root: Path = ROOT, verify: bool = False, sealed: Path = SEALED) -> list[str]:
    out = [f"held-out-like file in the tree: {rel}" for rel in heldout_like(root)]
    for name, digest in read_pins(root / "eval" / "pins.sha256").items():
        path = root / name
        if not path.is_file():
            out.append(f"pinned file missing: {name}")
        elif sha256(path) != digest:
            out.append(f"pinned file changed: {name} (a change needs a new registration)")
    if verify:
        expected = (root / "eval" / "heldout.sha256").read_text(encoding="utf-8").split()[0]
        if not sealed.is_file():
            out.append(f"sealed file not found at {sealed}")
        elif sha256(sealed) != expected:
            out.append("sealed held-out file does not match eval/heldout.sha256")
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    found = problems(verify="--verify" in argv)
    for line in found:
        print("FAIL:", line)
    if not found:
        print(
            "ok: no held-out file in the tree; pinned files unchanged"
            + ("; sealed file verified" if "--verify" in argv else "")
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
