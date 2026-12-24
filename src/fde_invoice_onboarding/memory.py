"""Remember mappings a person approved, so the same export needs no AI next time."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from .matching import Match
from .reader import Table
from .sources import ROOT


class MappingMemory:
    def __init__(self, folder: Path = ROOT / "data/approved_mappings"):
        self.folder = folder

    def path(self, customer: str, table: Table) -> Path:
        key = json.dumps([customer, sorted(table.headers)])
        return self.folder / f"{hashlib.sha256(key.encode()).hexdigest()}.json"

    def save(self, customer: str, table: Table, approved: list[Match]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps([asdict(m) for m in approved], ensure_ascii=False)
        self.path(customer, table).write_text(text, encoding="utf-8")

    def find(self, customer: str, table: Table) -> list[Match] | None:
        """Column order may change between files, but the names must be the same."""
        path = self.path(customer, table)
        if not path.exists():
            return None
        saved = {m["header"]: Match(**m) for m in json.loads(path.read_text(encoding="utf-8"))}
        return [saved[header] for header in table.headers]
