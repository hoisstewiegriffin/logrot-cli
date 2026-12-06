"""Size based rotation for nginx access logs."""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
import sys
from pathlib import Path

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_KEEP = 7
ARCHIVE_SUFFIX = ".gz"
UNITS = {"k": 1024, "m": 1024 * 1024, "g": 1024 * 1024 * 1024}


class RotationError(Exception):
    """Raised when a log file or directory cannot be processed."""


def parse_size(text: str) -> int:
    """Turn a size such as ``10M`` or ``4096`` into a byte count."""
    cleaned = str(text).strip().lower()
    if not cleaned:
        raise ValueError("size is empty")
    multiplier = 1
    if cleaned[-1] in UNITS:
        multiplier = UNITS[cleaned[-1]]
        cleaned = cleaned[:-1]
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"bad size: {text!r}") from exc
    if value < 0:
        raise ValueError("size must not be negative")
    return int(value * multiplier)


def human_size(count: int) -> str:
    """Render a byte count with a short binary suffix."""
    size = float(count)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GiB"


def archive_name(path: Path, index: int) -> Path:
    """Build the archive path for a given generation index."""
    return path.with_name(f"{path.name}.{index}{ARCHIVE_SUFFIX}")


def archive_index(path: Path, archive: Path) -> int:
    """Recover the generation index from an archive file name."""
    prefix = path.name + "."
    middle = archive.name[len(prefix):-len(ARCHIVE_SUFFIX)]
    return int(middle)


def existing_archives(path: Path) -> list[Path]:
    """List archives for ``path`` ordered by generation index."""
    prefix = path.name + "."
    found = []
    for candidate in path.parent.iterdir():
        if not candidate.is_file():
            continue
        if not candidate.name.startswith(prefix):
            continue
        if not candidate.name.endswith(ARCHIVE_SUFFIX):
            continue
        middle = candidate.name[len(prefix):-len(ARCHIVE_SUFFIX)]
        if middle.isdigit():
            found.append(candidate)
    return sorted(found, key=lambda item: archive_index(path, item))


def shift_archives(path: Path, keep: int) -> list[str]:
    """Bump every archive up one slot and drop anything past ``keep``."""
    removed = []
    for archive in reversed(existing_archives(path)):
        target = archive_index(path, archive) + 1
        if target > keep:
            archive.unlink()
            removed.append(archive.name)
            continue
        archive.replace(archive_name(path, target))
    return removed


def compress(path: Path) -> Path:
    """Gzip ``path`` into slot one and remove the live file."""
    target = archive_name(path, 1)
    if target.exists():
        target.unlink()
    with path.open("rb") as source, gzip.open(target, "wb", compresslevel=6) as sink:
        shutil.copyfileobj(source, sink)
    path.unlink()
    return target


def rotate_file(path: Path, max_bytes: int, keep: int, dry_run: bool = False) -> dict:
    """Rotate a single file when it reaches ``max_bytes``."""
    size = path.stat().st_size
    if size < max_bytes:
        return {"path": str(path), "size": size, "rotated": False, "pruned": []}
    if dry_run:
        return {"path": str(path), "size": size, "rotated": True, "dry_run": True, "pruned": []}
    pruned = shift_archives(path, keep)
    archive = compress(path)
    return {
        "path": str(path),
        "size": size,
        "rotated": True,
        "archive": str(archive),
        "pruned": pruned,
    }


def collect(directory: Path) -> list[Path]:
    """Return the live log files in ``directory``."""
    if not directory.is_dir():
        raise RotationError(f"not a directory: {directory}")
    return sorted(
        item
        for item in directory.iterdir()
        if item.is_file() and not item.name.endswith(ARCHIVE_SUFFIX)
    )


def run(directory: Path, max_bytes: int, keep: int, dry_run: bool = False) -> list[dict]:
    """Rotate every live log in ``directory``."""
    return [rotate_file(path, max_bytes, keep, dry_run) for path in collect(directory)]


def summarize(results: list[dict]) -> dict:
    """Fold per-file results into a report structure."""
    return {
        "rotated": [item for item in results if item["rotated"] and not item.get("dry_run")],
        "planned": [item for item in results if item.get("dry_run")],
        "pruned": [name for item in results for name in item.get("pruned", [])],
        "skipped": sum(1 for item in results if not item["rotated"]),
    }


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(prog="logrot", description="Rotate nginx logs by size")
    parser.add_argument("--dir", required=True, type=Path, help="directory holding the logs")
    parser.add_argument("--max-bytes", default=str(DEFAULT_MAX_BYTES), help="rotate at or above this size")
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="archives to retain per log")
    parser.add_argument("--dry-run", action="store_true", help="print the plan only")
    parser.add_argument("--json", action="store_true", dest="as_json", help="machine readable summary")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``logrot`` command."""
    args = build_parser().parse_args(argv)
    try:
        max_bytes = parse_size(args.max_bytes)
    except ValueError as exc:
        print(f"logrot: {exc}", file=sys.stderr)
        return 2
    if args.keep < 1:
        print("logrot: --keep must be at least 1", file=sys.stderr)
        return 2
    try:
        results = run(args.dir, max_bytes, args.keep, args.dry_run)
    except RotationError as exc:
        print(f"logrot: {exc}", file=sys.stderr)
        return 2
    summary = summarize(results)
    if args.as_json:
        print(json.dumps(summary, indent=2))
        return 0
    for item in results:
        if item["rotated"] and item.get("archive"):
            print(f"rotated {item['path']} ({human_size(item['size'])}) -> {item['archive']}")
        elif item.get("dry_run"):
            print(f"would rotate {item['path']} ({human_size(item['size'])})")
    for name in summary["pruned"]:
        print(f"pruned {name}")
    print(
        f"done: {len(summary['rotated'])} rotated, "
        f"{len(summary['pruned'])} pruned, {summary['skipped']} untouched"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
