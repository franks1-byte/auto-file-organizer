"""Core file organizer engine with dry-run, deduplication, watch mode, and undo."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import time
from typing import Callable

from .rules import DEFAULT_RULES, categorize_file

logger = logging.getLogger(__name__)

HISTORY_FILENAME = ".organizer_history.json"
DUPLICATES_FOLDER = "Duplicates"
IGNORED_FILES = {HISTORY_FILENAME, ".ds_store", "desktop.ini", "thumbs.db"}


@dataclass(frozen=True)
class MoveAction:
    source: str
    destination: str
    category: str
    reason: str  # "category" | "duplicate"


@dataclass(frozen=True)
class OrganizeResult:
    actions: list[MoveAction]
    moved_count: int
    duplicate_count: int
    dry_run: bool
    batch_id: str | None = None


def sha256_file(path: Path, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def unique_destination_path(dest: Path, reserved: set[Path]) -> Path:
    """Return a collision-safe destination path (`name (1).ext`, etc.)."""
    candidate = dest
    counter = 1
    while candidate.exists() or candidate in reserved:
        candidate = dest.with_name(f"{dest.stem} ({counter}){dest.suffix}")
        counter += 1
    return candidate


class FileOrganizer:
    """Organizes files in a directory into categorized folders safely."""

    def __init__(self, rules: dict[str, list[str]] | None = None) -> None:
        self.rules = rules if rules is not None else {k: list(v) for k, v in DEFAULT_RULES.items()}
        self._category_names = set(self.rules.keys()) | {"Other", DUPLICATES_FOLDER}

    def _history_path(self, source_dir: Path) -> Path:
        return source_dir / HISTORY_FILENAME

    def _load_history(self, source_dir: Path) -> list[dict[str, object]]:
        path = self._history_path(source_dir)
        if not path.exists():
            return []
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read history file %s: %s", path, exc)
            return []

    def _save_history(self, source_dir: Path, history: list[dict[str, object]]) -> None:
        path = self._history_path(source_dir)
        with path.open("w", encoding="utf-8") as fh:
            json.dump(history, fh, indent=2)
            fh.write("\n")

    def _iter_candidate_files(self, source_dir: Path, recursive: bool) -> list[Path]:
        candidates: list[Path] = []
        if recursive:
            for root, dirs, files in os.walk(source_dir):
                root_path = Path(root)
                # Do not recurse into managed category folders at top level
                if root_path == source_dir:
                    dirs[:] = [d for d in dirs if d not in self._category_names]
                for fname in sorted(files):
                    if fname.lower() in IGNORED_FILES:
                        continue
                    candidates.append(root_path / fname)
        else:
            for entry in sorted(source_dir.iterdir(), key=lambda p: p.name.lower()):
                if entry.is_file() and entry.name.lower() not in IGNORED_FILES:
                    candidates.append(entry)
        return candidates

    def _build_existing_hashes(self, source_dir: Path) -> dict[str, Path]:
        seen: dict[str, Path] = {}
        for category in self._category_names - {DUPLICATES_FOLDER}:
            cat_dir = source_dir / category
            if not cat_dir.is_dir():
                continue
            for existing in cat_dir.rglob("*"):
                if existing.is_file():
                    try:
                        seen[sha256_file(existing)] = existing
                    except OSError:
                        continue
        return seen

    def plan(
        self,
        source_dir: str | Path,
        recursive: bool = False,
        by_date: bool = False,
        dedupe: bool = False,
    ) -> list[MoveAction]:
        root = Path(source_dir).resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"Source directory does not exist: {root}")

        candidates = self._iter_candidate_files(root, recursive=recursive)
        seen_hashes: dict[str, Path] = self._build_existing_hashes(root) if dedupe else {}
        reserved: set[Path] = set()
        actions: list[MoveAction] = []

        for src in candidates:
            reason = "category"
            category = categorize_file(src, self.rules)

            if dedupe:
                file_hash = sha256_file(src)
                if file_hash in seen_hashes:
                    category = DUPLICATES_FOLDER
                    reason = "duplicate"
                else:
                    seen_hashes[file_hash] = src

            dest_dir = root / category
            if by_date and reason != "duplicate":
                mtime = datetime.fromtimestamp(src.stat().st_mtime)
                dest_dir = dest_dir / f"{mtime.year:04d}-{mtime.month:02d}"

            desired = dest_dir / src.name
            if src.resolve() == desired.resolve():
                continue
            final_dest = unique_destination_path(desired, reserved)
            reserved.add(final_dest)
            actions.append(
                MoveAction(
                    source=str(src),
                    destination=str(final_dest),
                    category=category,
                    reason=reason,
                )
            )
        return actions

    def organize(
        self,
        source_dir: str | Path,
        dry_run: bool = False,
        recursive: bool = False,
        by_date: bool = False,
        dedupe: bool = False,
    ) -> OrganizeResult:
        root = Path(source_dir).resolve()
        actions = self.plan(root, recursive=recursive, by_date=by_date, dedupe=dedupe)
        dup_count = sum(1 for a in actions if a.reason == "duplicate")

        if dry_run or not actions:
            return OrganizeResult(
                actions=actions,
                moved_count=0,
                duplicate_count=dup_count,
                dry_run=dry_run,
                batch_id=None,
            )

        executed: list[dict[str, str]] = []
        moved_count = 0
        for action in actions:
            src = Path(action.source)
            dst = Path(action.destination)
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                executed.append(asdict(action))
                moved_count += 1
                logger.info("Moved [%s] %s -> %s", action.reason, src.name, dst.relative_to(root))
            except OSError as exc:
                logger.error("Failed to move %s -> %s: %s", src, dst, exc)

        batch_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if executed:
            history = self._load_history(root)
            history.append({"batch_id": batch_id, "timestamp": datetime.now().isoformat(), "moves": executed})
            self._save_history(root, history)

        return OrganizeResult(
            actions=actions,
            moved_count=moved_count,
            duplicate_count=dup_count,
            dry_run=False,
            batch_id=batch_id if executed else None,
        )

    def undo(self, source_dir: str | Path) -> int:
        """Undo the most recent organize batch and clean up emptied folders."""
        root = Path(source_dir).resolve()
        history = self._load_history(root)
        if not history:
            return 0

        last_batch = history.pop()
        moves = list(reversed(last_batch.get("moves", [])))
        restored = 0
        touched_dirs: set[Path] = set()

        for move in moves:
            src = Path(move["source"])
            dst = Path(move["destination"])
            if not dst.exists():
                logger.warning("Cannot restore missing file: %s", dst)
                continue
            src.parent.mkdir(parents=True, exist_ok=True)
            restore_target = src if not src.exists() else unique_destination_path(src, set())
            shutil.move(str(dst), str(restore_target))
            touched_dirs.add(dst.parent)
            restored += 1
            logger.info("Restored %s -> %s", dst.name, restore_target)

        # Clean up empty directories created inside source_dir
        for directory in sorted(touched_dirs, key=lambda p: len(p.parts), reverse=True):
            current = directory
            while current != root and current.exists() and root in current.parents:
                try:
                    current.rmdir()
                    current = current.parent
                except OSError:
                    break

        if history:
            self._save_history(root, history)
        elif self._history_path(root).exists():
            self._history_path(root).unlink()

        return restored

    def watch(
        self,
        source_dir: str | Path,
        interval: float = 2.0,
        max_cycles: int | None = None,
        recursive: bool = False,
        by_date: bool = False,
        dedupe: bool = False,
        on_batch: Callable[[OrganizeResult], None] | None = None,
    ) -> int:
        """Poll source_dir and organize newly dropped files."""
        cycles = 0
        total_moved = 0
        try:
            while max_cycles is None or cycles < max_cycles:
                result = self.organize(source_dir, recursive=recursive, by_date=by_date, dedupe=dedupe)
                total_moved += result.moved_count
                if result.moved_count and on_batch:
                    on_batch(result)
                cycles += 1
                if max_cycles is None or cycles < max_cycles:
                    time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("Stopped watching %s", source_dir)
        return total_moved


def create_demo_folder(target_dir: str | Path) -> list[Path]:
    """Populate a safe sandbox directory with sample cluttered files."""
    root = Path(target_dir)
    root.mkdir(parents=True, exist_ok=True)
    samples = {
        "vacation_photo.jpg": b"jpeg-demo-bytes-001",
        "vacation_photo_copy.jpg": b"jpeg-demo-bytes-001",  # intentional duplicate
        "screenshot.png": b"png-demo-bytes",
        "resume_2026.pdf": b"%PDF-1.4 demo",
        "notes.md": b"# Meeting notes\n",
        "budget.xlsx": b"xlsx-demo",
        "pitch_deck.pptx": b"pptx-demo",
        "clip.mp4": b"mp4-demo",
        "song.mp3": b"mp3-demo",
        "backup.zip": b"zip-demo",
        "script.py": b"print('hello world')\n",
        "setup.exe": b"installer-demo",
        "unknown.xyz": b"misc data",
    }
    created: list[Path] = []
    for name, content in samples.items():
        file_path = root / name
        file_path.write_bytes(content)
        created.append(file_path)
    return created
