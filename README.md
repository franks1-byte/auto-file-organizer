# Automatic File Organizer Script

A zero-dependency Python automation utility that sorts cluttered folders (like `Downloads`) by file extension into clean category directories — with dry-run previews, collision-safe renaming, SHA-256 duplicate detection, date subfolders, watch mode, and undo history.

## Features

- **Smart extension rules** — `Images`, `Documents`, `Spreadsheets`, `Presentations`, `Videos`, `Audio`, `Archives`, `Code`, `Installers`, and `Other`.
- **Custom JSON rules** — extend or override defaults with `--rules my_rules.json`.
- **Dry-run preview** — inspect every planned move before touching disk.
- **Collision-safe renaming** — automatically names conflicts `file (1).ext` so nothing is overwritten.
- **SHA-256 deduplication** — isolates identical copies into `Duplicates/`.
- **Date grouping & recursive mode** — organize into `Category/YYYY-MM/` across nested folders.
- **Undo manifest** — restores the last batch cleanly and deletes emptied category folders.
- **Watch mode** — polls and organizes newly downloaded files automatically.

## Setup

Requires Python 3.10+ (standard library only).

```bash
git clone https://github.com/franks1-byte/auto-file-organizer.git
cd auto-file-organizer
```

## Usage

```bash
# View built-in extension rules
python -m file_organizer rules

# Create a safe cluttered sandbox folder
python -m file_organizer create-demo demo_downloads

# Preview moves without touching disk
python -m file_organizer organize demo_downloads --dry-run --dedupe

# Execute organization with date subfolders & duplicate isolation
python -m file_organizer organize demo_downloads --dedupe --by-date

# Undo the last batch
python -m file_organizer undo demo_downloads

# Watch a folder continuously
python -m file_organizer watch ~/Downloads --interval 5 --dedupe
```

## Testing

```bash
python -m unittest discover -s tests -v
```
