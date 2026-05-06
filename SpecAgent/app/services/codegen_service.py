from __future__ import annotations

from pathlib import Path
import re
from app.models.schemas import ProjectScan
from app.services.markdown_service import MarkdownService
from app.services.llm_service import LLMService


class CodegenService:
    def __init__(self):
        self.markdown = MarkdownService()
        self.llm = LLMService()

    def _read_md(self, specs_dir: Path, name: str) -> str:
        path = specs_dir / name
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")

    def _backup_file(self, source: Path, backup_root: Path, relative_file: str):
        backup_path = backup_root / f"{relative_file}.bak"
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path.write_text(source.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")

    def _extract_ac(self, spec_content: str) -> list[str]:
        match = re.search(r"^##\s+Acceptance Criteria\s*$([\s\S]*)", spec_content, flags=re.MULTILINE)
        if not match:
            return []
        body = match.group(1)
        items = []
        for line in body.splitlines():
            m = re.match(r"^\s*\d+[\.)]\s+(.*)$", line.strip())
            if m:
                items.append(m.group(1).strip())
        return items

    def _fallback_modify(self, current: str, ac_list: list[str]) -> str:
        note = "\n\n// Updated by SpecAgent based on Acceptance Criteria:\n"
        for idx, ac in enumerate(ac_list, start=1):
            note += f"// {idx}. {ac}\n"
        return current if note in current else current + note

    def _fallback_create(self, relative_file: str, ac_list: list[str]) -> str:
        lines = [f"// Created by SpecAgent for {relative_file}"]
        for idx, ac in enumerate(ac_list, start=1):
            lines.append(f"// AC {idx}: {ac}")
        lines.append("export {};\n")
        return "\n".join(lines)

    def _generate_content(self, instruction: str, context: str, fallback: str) -> str:
        if not self.llm.available():
            return fallback
        prompt = f"{instruction}\n\n{context}"
        generated = self.llm.complete(prompt)
        return generated.strip() or fallback

    def generate_code(self, project_root: Path, us_id: str, scan: ProjectScan) -> dict:
        specs_dir = project_root / "specs" / us_id
        plan_content = self._read_md(specs_dir, "plan.md")
        constitution = self._read_md(specs_dir, "constitution.md")
        spec = self._read_md(specs_dir, "spec.md")
        plan = plan_content
        tasks = self._read_md(specs_dir, "tasks.md")
        ac_list = self._extract_ac(spec)

        targets = self.markdown.parse_plan_targets(plan_content)
        if not targets:
            raise ValueError("No valid implementation targets found in plan.md.")

        backup_root = specs_dir / "backup"
        generated_files: list[str] = []
        warnings: list[str] = []
        unexpected: list[str] = []

        planned_create = {t.file for t in targets if t.action == "CREATE"}
        produced_create = set()

        file_tree_blob = "\n".join(scan.file_paths)
        ac_blob = "\n".join(f"{idx}. {text}" for idx, text in enumerate(ac_list, start=1))

        for target in targets:
            relative = target.file.replace("\\", "/")
            full_path = project_root / relative
            existed_before = full_path.exists()

            if target.action == "MODIFY":
                if not existed_before:
                    warnings.append(f"Planned MODIFY file does not exist: {relative}")
                    continue
                self._backup_file(full_path, backup_root, relative)
                current = full_path.read_text(encoding="utf-8", errors="ignore")
                context = (
                    f"Acceptance Criteria:\n{ac_blob}\n\n"
                    f"Project tree:\n{file_tree_blob}\n\n"
                    f"Tech stack:\n{scan.tech_stack}\n\n"
                    f"constitution.md:\n{constitution}\n\n"
                    f"spec.md:\n{spec}\n\n"
                    f"plan.md:\n{plan}\n\n"
                    f"tasks.md:\n{tasks}\n\n"
                    f"Existing file content ({relative}):\n{current}\n"
                )
                instruction = (
                    "MODIFY this existing file. Preserve ALL existing logic. "
                    "Only add or change what the Acceptance Criteria requires. Do NOT recreate the file."
                )
                updated = self._generate_content(instruction, context, self._fallback_modify(current, ac_list))
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_text(updated, encoding="utf-8")
                generated_files.append(relative)
            else:  # CREATE
                if existed_before:
                    warnings.append(f"Planned CREATE file already exists: {relative}. Skipping create.")
                    continue
                context = (
                    f"Acceptance Criteria:\n{ac_blob}\n\n"
                    f"Project tree:\n{file_tree_blob}\n\n"
                    f"Tech stack:\n{scan.tech_stack}\n\n"
                    f"constitution.md:\n{constitution}\n\n"
                    f"spec.md:\n{spec}\n\n"
                    f"plan.md:\n{plan}\n\n"
                    f"tasks.md:\n{tasks}\n"
                )
                instruction = "CREATE this new file. Implement only the Acceptance Criteria items listed below."
                created = self._generate_content(instruction, context, self._fallback_create(relative, ac_list))
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_text(created, encoding="utf-8")
                generated_files.append(relative)
                produced_create.add(relative)

            if not existed_before and relative not in planned_create:
                unexpected.append(relative)

        for path in planned_create:
            if path not in produced_create:
                warnings.append(f"File {path} was planned but not generated")

        if unexpected:
            raise ValueError(
                "\n".join(
                    f"Unexpected file generated: {p}. Not in plan.md targets and does not exist on disk." for p in unexpected
                )
            )

        return {
            "generated_files": generated_files,
            "warnings": warnings,
            "backup_dir": str(backup_root),
        }
