"""Unit and CLI tests for Automatic File Organizer."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from file_organizer.cli import main
from file_organizer.organizer import DUPLICATES_FOLDER, FileOrganizer, create_demo_folder
from file_organizer.rules import categorize_file, load_rules


class FileOrganizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name) / "downloads"
        self.root.mkdir()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_categorize_and_custom_rules(self) -> None:
        default = load_rules()
        self.assertEqual(categorize_file(Path("photo.JPG"), default), "Images")
        self.assertEqual(categorize_file(Path("report.pdf"), default), "Documents")
        self.assertEqual(categorize_file(Path("mystery.foo"), default), "Other")

        custom_path = Path(self.tmpdir.name) / "rules.json"
        custom_path.write_text(json.dumps({"CAD": [".stl", "obj"]}), encoding="utf-8")
        merged = load_rules(custom_path)
        self.assertEqual(categorize_file(Path("gear.stl"), merged), "CAD")
        self.assertEqual(categorize_file(Path("mesh.OBJ"), merged), "CAD")

    def test_dry_run_does_not_modify_disk(self) -> None:
        create_demo_folder(self.root)
        org = FileOrganizer()
        res = org.organize(self.root, dry_run=True, dedupe=True)
        self.assertEqual(res.moved_count, 0)
        self.assertEqual(res.duplicate_count, 1)
        self.assertGreater(len(res.actions), 10)
        self.assertTrue((self.root / "vacation_photo.jpg").exists())
        self.assertFalse((self.root / "Images").exists())

    def test_organize_collision_dedupe_and_undo(self) -> None:
        (self.root / "a.jpg").write_bytes(b"same-content")
        (self.root / "b.jpg").write_bytes(b"same-content")
        (self.root / "notes.txt").write_bytes(b"hello")
        (self.root / "Images").mkdir()
        existing_img = self.root / "Images" / "c.jpg"
        existing_img.write_bytes(b"unique-content")
        (self.root / "c.jpg").write_bytes(b"other-unique-content")

        org = FileOrganizer()
        res = org.organize(self.root, dedupe=True)
        self.assertEqual(res.moved_count, 4)
        self.assertEqual(res.duplicate_count, 1)
        self.assertTrue((self.root / "Images" / "a.jpg").exists())
        self.assertTrue((self.root / DUPLICATES_FOLDER / "b.jpg").exists())
        self.assertTrue((self.root / "Images" / "c (1).jpg").exists())
        self.assertTrue((self.root / "Documents" / "notes.txt").exists())

        restored = org.undo(self.root)
        self.assertEqual(restored, 4)
        self.assertTrue((self.root / "a.jpg").exists())
        self.assertTrue((self.root / "b.jpg").exists())
        self.assertTrue((self.root / "c.jpg").exists())
        self.assertTrue((self.root / "notes.txt").exists())
        self.assertFalse((self.root / "Documents").exists())
        self.assertFalse((self.root / DUPLICATES_FOLDER).exists())
        self.assertTrue(existing_img.exists())

    def test_by_date_and_recursive(self) -> None:
        nested = self.root / "unsorted"
        nested.mkdir()
        (nested / "clip.mp4").write_bytes(b"video")

        org = FileOrganizer()
        res = org.organize(self.root, recursive=True, by_date=True)
        self.assertEqual(res.moved_count, 1)
        moved_files = list((self.root / "Videos").rglob("clip.mp4"))
        self.assertEqual(len(moved_files), 1)
        self.assertRegex(moved_files[0].parent.name, r"^\d{4}-\d{2}$")

    def test_watch_single_cycle_and_cli(self) -> None:
        (self.root / "song.mp3").write_bytes(b"audio")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc = main(["watch", str(self.root), "--interval", "0.01", "--max-cycles", "1"])
        self.assertEqual(rc, 0)
        self.assertTrue((self.root / "Audio" / "song.mp3").exists())
        self.assertIn("Total moved: 1", stdout.getvalue())

    def test_cli_create_demo_and_organize_undo(self) -> None:
        demo_dir = Path(self.tmpdir.name) / "demo"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(["create-demo", str(demo_dir)]), 0)
            self.assertEqual(main(["organize", str(demo_dir), "--dedupe"]), 0)
            self.assertEqual(main(["undo", str(demo_dir)]), 0)
        self.assertTrue((demo_dir / "resume_2026.pdf").exists())


if __name__ == "__main__":
    unittest.main()
