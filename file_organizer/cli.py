"""Command-line interface for the Automatic File Organizer."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Sequence

from .organizer import FileOrganizer, OrganizeResult, create_demo_folder
from .rules import DEFAULT_RULES, load_rules


def _print_result(result: OrganizeResult) -> None:
    if not result.actions:
        print("Directory is already clean — no files to organize.")
        return
    verb = "WOULD MOVE" if result.dry_run else "MOVED"
    for action in result.actions:
        print(f"[{verb:<10}] ({action.category:<13}) {action.source} -> {action.destination}")
    print(
        f"\nSummary: {len(result.actions)} planned, "
        f"{result.moved_count} moved, {result.duplicate_count} duplicate(s)."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="file_organizer",
        description="Automatically organize cluttered folders by file extension with undo, dedupe, and watch mode.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_org = sub.add_parser("organize", help="Organize files in a target directory.")
    p_org.add_argument("source", help="Directory to organize.")
    p_org.add_argument("--dry-run", action="store_true", help="Preview changes without moving files.")
    p_org.add_argument("--recursive", action="store_true", help="Scan nested non-category subfolders.")
    p_org.add_argument("--by-date", action="store_true", help="Group into YYYY-MM subfolders inside categories.")
    p_org.add_argument("--dedupe", action="store_true", help="Move identical SHA-256 duplicates to Duplicates/.")
    p_org.add_argument("--rules", default=None, help="Optional JSON file extending/overriding default rules.")

    p_undo = sub.add_parser("undo", help="Undo the most recent organize batch.")
    p_undo.add_argument("source", help="Directory to restore.")

    p_watch = sub.add_parser("watch", help="Continuously watch a directory and organize new files.")
    p_watch.add_argument("source", help="Directory to monitor.")
    p_watch.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds.")
    p_watch.add_argument("--max-cycles", type=int, default=None, help="Stop after N poll cycles.")
    p_watch.add_argument("--recursive", action="store_true")
    p_watch.add_argument("--by-date", action="store_true")
    p_watch.add_argument("--dedupe", action="store_true")
    p_watch.add_argument("--rules", default=None)

    sub.add_parser("rules", help="Display the built-in extension rules.")

    p_demo = sub.add_parser("create-demo", help="Create a sample cluttered folder for testing.")
    p_demo.add_argument("target", nargs="?", default="demo_downloads", help="Folder path to create.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    try:
        if args.command == "rules":
            for category, exts in DEFAULT_RULES.items():
                print(f"{category:<14}: {', '.join(exts)}")
            return 0

        if args.command == "create-demo":
            created = create_demo_folder(args.target)
            print(f"Created {len(created)} sample files in {args.target}")
            return 0

        if args.command == "organize":
            rules = load_rules(args.rules)
            org = FileOrganizer(rules)
            res = org.organize(
                args.source,
                dry_run=args.dry_run,
                recursive=args.recursive,
                by_date=args.by_date,
                dedupe=args.dedupe,
            )
            _print_result(res)
            return 0

        if args.command == "undo":
            org = FileOrganizer()
            restored = org.undo(args.source)
            print(f"Restored {restored} file(s) from the latest organize batch.")
            return 0

        if args.command == "watch":
            rules = load_rules(args.rules)
            org = FileOrganizer(rules)
            print(f"Watching {args.source} (interval={args.interval}s). Press Ctrl+C to stop.")
            total = org.watch(
                args.source,
                interval=args.interval,
                max_cycles=args.max_cycles,
                recursive=args.recursive,
                by_date=args.by_date,
                dedupe=args.dedupe,
                on_batch=_print_result,
            )
            print(f"Watch finished. Total moved: {total}")
            return 0

    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0
