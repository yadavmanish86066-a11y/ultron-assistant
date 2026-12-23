"""Loader and manager for tasks.nd (with fallback to tasks.md)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from config import TASKS_FALLBACK_FILE, TASKS_FILE


def get_tasks_path(tasks_path: Optional[Path] = None) -> Path:
    if tasks_path is not None:
        return tasks_path
    if TASKS_FILE.exists():
        return TASKS_FILE
    if TASKS_FALLBACK_FILE.exists():
        return TASKS_FALLBACK_FILE
    return TASKS_FILE


def parse_tasks_text(raw: str) -> List[Dict[str, object]]:
    """Parse markdown-style checklists, bullets, and numbered items from tasks.nd."""
    items: List[Dict[str, object]] = []
    section = "General"
    idx = 0

    for line_no, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("# "):
            continue
        if stripped.startswith("## "):
            section = stripped[3:].strip() or "General"
            continue
        if stripped.startswith("#"):
            # Comment line in tasks.nd
            continue

        cb = re.match(r"^[-*]\s+\[([ xX])\]\s+(.+)$", stripped)
        if cb:
            idx += 1
            items.append(
                {
                    "id": idx,
                    "line": line_no,
                    "section": section,
                    "text": cb.group(2).strip(),
                    "done": cb.group(1).lower() == "x",
                }
            )
            continue

        bullet = re.match(r"^(?:[-*]|\d+\.)\s+(.+)$", stripped)
        if bullet:
            idx += 1
            items.append(
                {
                    "id": idx,
                    "line": line_no,
                    "section": section,
                    "text": bullet.group(1).strip(),
                    "done": False,
                }
            )

    return items


class TasksManager:
    """Reads tasks.nd on startup and allows live updates."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = get_tasks_path(path)
        self.raw_text: str = ""
        self.items: List[Dict[str, object]] = []
        self.reload()

    def reload(self) -> List[Dict[str, object]]:
        if not self.path.exists():
            self.path.write_text(
                "# ULTRON Tasks (tasks.nd)\n\n## Priorities\n- [ ] Apne tasks yahan add karo, boss!\n",
                encoding="utf-8",
            )
        self.raw_text = self.path.read_text(encoding="utf-8")
        self.items = parse_tasks_text(self.raw_text)
        return self.items

    def get_all(self) -> Dict[str, object]:
        self.reload()
        pending = sum(1 for item in self.items if not item["done"])
        return {
            "file": self.path.name,
            "path": str(self.path),
            "raw": self.raw_text,
            "items": self.items,
            "pending_count": pending,
            "total_count": len(self.items),
        }

    def add_task(self, text: str) -> Dict[str, object]:
        clean = text.strip()
        if not clean:
            raise ValueError("Task text cannot be empty")
        self.reload()
        content = self.raw_text.rstrip()
        updated = f"{content}\n- [ ] {clean}\n" if content else f"# ULTRON Tasks (tasks.nd)\n\n- [ ] {clean}\n"
        self.path.write_text(updated, encoding="utf-8")
        self.reload()
        return self.items[-1]

    def toggle_task(self, task_id: int) -> Dict[str, object]:
        self.reload()
        target = next((it for it in self.items if it["id"] == task_id), None)
        if not target:
            raise KeyError(f"Task {task_id} not found")

        lines = self.raw_text.splitlines()
        line_idx = int(target["line"]) - 1
        line = lines[line_idx]
        if re.match(r"^\s*[-*]\s+\[[ xX]\]\s+", line):
            if target["done"]:
                lines[line_idx] = re.sub(r"\[[xX]\]", "[ ]", line, count=1)
            else:
                lines[line_idx] = re.sub(r"\[ \]", "[x]", line, count=1)
        else:
            lines[line_idx] = re.sub(r"^(\s*[-*]\s+)", r"\1[x] ", line, count=1)

        self.path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        self.reload()
        return next(it for it in self.items if it["id"] == task_id)

    def save_raw(self, raw: str) -> Dict[str, object]:
        self.path.write_text(raw, encoding="utf-8")
        return self.get_all()

    def format_for_prompt(self) -> str:
        self.reload()
        if not self.items:
            return "No tasks listed in tasks.nd yet."
        lines = []
        for item in self.items:
            mark = "DONE" if item["done"] else "TODO"
            lines.append(f"- [{mark}] ({item['section']}) {item['text']}")
        return "\n".join(lines)
