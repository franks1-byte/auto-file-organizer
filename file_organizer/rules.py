"""Extension-to-category mapping rules for the Automatic File Organizer."""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_RULES: dict[str, list[str]] = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".tiff", ".heic"],
    "Documents": [".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".epub"],
    "Spreadsheets": [".csv", ".xls", ".xlsx", ".ods", ".tsv"],
    "Presentations": [".ppt", ".pptx", ".odp", ".key"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"],
    "Audio": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"],
    "Code": [".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".yaml", ".yml", ".sql", ".sh", ".ps1", ".c", ".cpp", ".java", ".go", ".rs"],
    "Installers": [".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".apk"],
}


def build_extension_index(rules: dict[str, list[str]]) -> dict[str, str]:
    """Invert category->extensions map into lowercase extension->category lookup."""
    index: dict[str, str] = {}
    for category, extensions in rules.items():
        for ext in extensions:
            norm = ext.strip().lower()
            if norm and not norm.startswith("."):
                norm = f".{norm}"
            if norm:
                index[norm] = category
    return index


def load_rules(custom_json_path: str | Path | None = None) -> dict[str, list[str]]:
    """Load default rules or merge/override with a custom JSON rules file."""
    if custom_json_path is None:
        return {k: list(v) for k, v in DEFAULT_RULES.items()}

    path = Path(custom_json_path)
    if not path.exists():
        raise FileNotFoundError(f"Custom rules file not found: {path}")

    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Custom rules JSON must be an object mapping category names to extension lists.")

    merged: dict[str, list[str]] = {k: list(v) for k, v in DEFAULT_RULES.items()}
    for category, exts in data.items():
        if not isinstance(exts, list) or not all(isinstance(e, str) for e in exts):
            raise ValueError(f"Extensions for category {category!r} must be a list of strings.")
        merged[category.strip()] = [e.strip().lower() if e.startswith(".") else f".{e.strip().lower()}" for e in exts]
    return merged


def categorize_file(path: Path, rules: dict[str, list[str]]) -> str:
    """Return the destination category folder for a file path."""
    index = build_extension_index(rules)
    return index.get(path.suffix.lower(), "Other")
