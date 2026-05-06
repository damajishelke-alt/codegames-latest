from __future__ import annotations

from pathlib import Path


class RollbackService:
    def rollback(self, project_root: Path, us_id: str) -> list[str]:
        backup_root = project_root / "specs" / us_id / "backup"
        if not backup_root.exists():
            return []

        restored = []
        for bak in backup_root.rglob("*.bak"):
            relative_with_bak = bak.relative_to(backup_root)
            original_rel = str(relative_with_bak).replace("\\", "/")
            if not original_rel.endswith(".bak"):
                continue
            original_rel = original_rel[:-4]
            target = project_root / original_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(bak.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
            restored.append(original_rel)
        return restored
