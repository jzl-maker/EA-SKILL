#!/usr/bin/env python
"""Report firmware build entry points without running project code."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

IGNORED_DIRS = {
    "build", "dist", "node_modules", "managed_components", "venv", "sdk",
    "objects", "listings", "debug", "release", "__pycache__",
}


def detect(root: Path, max_depth: int) -> list[dict[str, object]]:
    candidates = []
    for directory, dirs, files in os.walk(root):
        folder = Path(directory)
        depth = len(folder.relative_to(root).parts)
        dirs[:] = sorted(
            name for name in dirs
            if depth < max_depth and not name.startswith(".")
            and name.lower() not in IGNORED_DIRS
            and not name.lower().startswith(("cmake-build-", "build-"))
            and not (folder / name).is_symlink()
            and not getattr(folder / name, "is_junction", lambda: False)()
        )
        entries = {
            name.lower(): folder / name
            for name in sorted(files)
            if (folder / name).is_file() and not (folder / name).is_symlink()
        }
        if "cmakecache.txt" in entries and folder != root:
            dirs.clear()
            continue

        def add(system: str, entry: Path, **details: object) -> None:
            candidates.append({
                "build_system": system,
                "directory": folder.relative_to(root).as_posix(),
                "entry": entry.relative_to(root).as_posix(),
                **details,
            })

        if "platformio.ini" in entries:
            entry = entries["platformio.ini"]
            config = entry.read_text(encoding="utf-8-sig", errors="replace")
            envs = re.findall(r"^\s*\[env:([^\]\r\n]+)\]", config, re.MULTILINE)
            esp32 = bool(re.search(r"^\s*platform\s*=.*espressif32", config, re.MULTILINE | re.I))
            add("platformio", entry, environments=envs, esp32_hint=esp32)
        if "cmakelists.txt" in entries:
            entry = entries["cmakelists.txt"]
            cmake = entry.read_text(encoding="utf-8-sig", errors="replace")
            is_idf = bool(re.search(
                r"^\s*include\s*\([^)]*[/\\]project\.cmake", cmake, re.MULTILINE | re.I
            ))
            if is_idf or re.search(r"^\s*project\s*\(", cmake, re.MULTILINE | re.I) or "cmakepresets.json" in entries:
                add("esp-idf" if is_idf else "cmake", entry)
        makefile = next((entries[name] for name in ("gnumakefile", "makefile") if name in entries), None)
        if makefile:
            add("make", makefile)
        for entry in entries.values():
            suffix = entry.suffix.lower()
            if suffix == ".uvproj" and entry.with_suffix(".uvprojx").name.lower() in entries:
                continue
            if suffix in {".uvprojx", ".uvproj", ".ewp"}:
                add("iar" if suffix == ".ewp" else "keil", entry)
        sketch = entries.get(f"{folder.name.lower()}.ino")
        if sketch:
            add("arduino", sketch)
    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--depth", type=int, default=3, help="maximum directory depth, root = 0")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir() or args.depth < 0:
        parser.error("--root must be a directory and --depth must be non-negative")
    try:
        candidates = detect(root, args.depth)
    except OSError as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps({"root": str(root), "candidates": candidates}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
