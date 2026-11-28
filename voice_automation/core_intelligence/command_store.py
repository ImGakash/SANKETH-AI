"""
command_store.py — SANKETH-AI Phase 2 & 3 Command Repository.
Parses, indexes, and manages system commands classified by application/domain from commands.txt.
"""

from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple


class CommandStore:
    def __init__(self, commands_path: str | Path | None = None):
        if commands_path is None:
            # Default to data_requirements/commands.txt relative to project root
            base_dir = Path(__file__).resolve().parent.parent
            self.commands_path = base_dir / "data_requirements" / "commands.txt"
        else:
            self.commands_path = Path(commands_path)
            # If path does not exist as given, try finding it inside data_requirements
            if not self.commands_path.exists():
                candidate = Path(__file__).resolve().parent.parent / "data_requirements" / self.commands_path.name
                if candidate.exists():
                    self.commands_path = candidate

        self.commands: Dict[int, str] = {}
        self.command_categories: Dict[int, str] = {}
        self.categories: Dict[str, List[int]] = {}
        self.raw_lines: List[str] = []
        self.load()

    def load(self) -> None:
        """Loads and parses classified commands from commands.txt."""
        if not self.commands_path.exists():
            raise FileNotFoundError(f"Commands file not found at: {self.commands_path.resolve()}")

        self.commands.clear()
        self.command_categories.clear()
        self.categories.clear()
        self.raw_lines.clear()

        current_category = "GENERAL SYSTEM COMMANDS"

        with open(self.commands_path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                self.raw_lines.append(stripped)

                # Check if this line is a category header, e.g.:
                # # [CATEGORY: DISPLAY & SCREEN BRIGHTNESS]
                # [CATEGORY: DISPLAY & SCREEN BRIGHTNESS]
                cat_match = re.search(r"\[(?:CATEGORY:\s*)?([A-Za-z0-9\s\,\&\-\/\(\)\:]+)\]", stripped, re.IGNORECASE)
                if cat_match and not re.search(r"^\d+[\.\:\-\)]", stripped):
                    cat_name = cat_match.group(1).strip()
                    if cat_name.upper().startswith("CATEGORY:"):
                        cat_name = cat_name[9:].strip()
                    current_category = cat_name.strip()
                    if current_category not in self.categories:
                        self.categories[current_category] = []
                    continue

                # Ignore decorative dividers or non-command comments
                if stripped.startswith(("#", "//", "/*", "*/", "==", "--")) and not re.search(r"^\d+[\.\:\-\)]", stripped):
                    continue

                # Parse numbered command patterns like "1. Increase screen brightness" or "1: ..."
                match = re.match(r"^(\d+)[\.\:\-\)]\s*(.+)$", stripped)
                if match:
                    cmd_id = int(match.group(1))
                    cmd_text = match.group(2).strip()
                    self.commands[cmd_id] = cmd_text
                    self.command_categories[cmd_id] = current_category
                    if current_category not in self.categories:
                        self.categories[current_category] = []
                    self.categories[current_category].append(cmd_id)
                else:
                    if stripped.startswith("#"):
                        continue
                    next_id = max(self.commands.keys(), default=0) + 1
                    self.commands[next_id] = stripped
                    self.command_categories[next_id] = current_category
                    if current_category not in self.categories:
                        self.categories[current_category] = []
                    self.categories[current_category].append(next_id)

    def get_by_id(self, cmd_id: int) -> Optional[str]:
        """Returns the command description for a given ID."""
        return self.commands.get(cmd_id)

    def get_category_by_id(self, cmd_id: int) -> str:
        """Returns the category name for a given command ID."""
        return self.command_categories.get(cmd_id, "GENERAL")

    def find_id_by_text(self, text: str) -> Optional[int]:
        """Case-insensitive exact or substring match."""
        norm = text.strip().lower()
        for cid, ctext in self.commands.items():
            if norm == ctext.lower():
                return cid
        for cid, ctext in self.commands.items():
            if norm in ctext.lower() or ctext.lower() in norm:
                return cid
        return None

    def get_all(self) -> Dict[int, str]:
        """Returns dictionary of all commands."""
        return self.commands

    def get_prompt_text(self) -> str:
        """Formats classified commands into structured categorized sections for LLM context."""
        if not self.categories:
            return "\n".join(f"{cid}. {text}" for cid, text in sorted(self.commands.items()))

        prompt_parts = []
        for cat, cids in self.categories.items():
            if not cids:
                continue
            prompt_parts.append(f"\n[CATEGORY: {cat}]")
            for cid in sorted(cids):
                prompt_parts.append(f"{cid}. {self.commands[cid]}")
        return "\n".join(prompt_parts).strip()

    def __len__(self) -> int:
        return len(self.commands)


if __name__ == "__main__":
    store = CommandStore()
    print(f"Loaded {len(store)} commands across {len(store.categories)} categories from {store.commands_path.name}.\n")
    for cat, ids in store.categories.items():
        print(f"  📁 {cat:40s} ({len(ids):2d} cmds) : IDs {min(ids):3d}..{max(ids):3d}")
