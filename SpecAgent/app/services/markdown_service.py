from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from app.models.schemas import ParsedStory, ProjectScan, ImplementationTarget


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


class MarkdownService:
    _ALL_SUPPORTED_MD_FILES = [
        "constitution.md",
        "spec.md",
        "plan.md",
        "tasks.md",
        "checklist.md",
        "clarification.md",
        "api-contracts.md",
        "data-model.md",
        "test-scenarios.md",
        "ux-flows.md",
    ]

    def specs_dir(self, root: Path, us_id: str) -> Path:
        path = root / "specs" / us_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _replace_section(self, existing: str, section: str, content: str) -> str:
        pattern = re.compile(rf"(^##\s+{re.escape(section)}\s*$)([\s\S]*?)(?=^##\s+|\Z)", re.MULTILINE)
        replacement = f"## {section}\n{content.strip()}\n\n"
        if pattern.search(existing):
            return pattern.sub(replacement, existing)
        return existing.rstrip() + "\n\n" + replacement

    def _append_timestamped_block(self, existing: str, title: str, content: str) -> str:
        return (
            existing.rstrip()
            + f"\n\n## Updated {_timestamp()}\n"
            + (f"### {title}\n" if title else "")
            + content.strip()
            + "\n"
        )

    def _write_smart(self, file_path: Path, content: str, section_mode: str | None = None, section_name: str | None = None):
        if not file_path.exists():
            file_path.write_text(content, encoding="utf-8")
            return
        existing = file_path.read_text(encoding="utf-8", errors="ignore")

        if section_mode == "replace_section" and section_name:
            updated = self._replace_section(existing, section_name, content)
        elif section_mode == "append_timestamped":
            updated = self._append_timestamped_block(existing, "", content)
        else:
            updated = self._append_timestamped_block(existing, "", content)
        file_path.write_text(updated, encoding="utf-8")

    def _derive_targets(self, story: ParsedStory, scan: ProjectScan) -> list[ImplementationTarget]:
        targets: list[ImplementationTarget] = []
        existing = set(scan.file_paths)

        for ac in story.acceptance_criteria:
            words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", ac.text)]
            candidate = None
            score = -1
            for path in scan.file_paths:
                p = path.lower()
                s = sum(1 for w in words if w in p)
                if s > score:
                    score = s
                    candidate = path

            if candidate and score > 0:
                action = "MODIFY"
                file_path = candidate
            else:
                inferred = f"src/us_{story.us_id}/ac_{ac.number}.ts"
                action = "MODIFY" if inferred in existing else "CREATE"
                file_path = inferred

            reason = f"Derived from AC #{ac.number}: {ac.text[:100]}"
            if not any(t.file == file_path for t in targets):
                targets.append(ImplementationTarget(file=file_path, action=action, reason=reason))

        return targets

    def _render_constitution(self, scan: ProjectScan) -> str:
        return (
            "# constitution.md\n\n"
            "## Existing Components\n"
            + ("\n".join(f"- {c}" for c in scan.components) or "- None detected")
            + "\n\n## CSS Design Tokens\n"
            + ("\n".join(f"- {t}" for t in scan.css_tokens) or "- None detected")
            + "\n\n## Existing Routes\n"
            + ("\n".join(f"- {r}" for r in scan.routes) or "- None detected")
            + "\n\n## Tech Stack\n"
            + f"- dependencies: {scan.tech_stack.get('dependencies', {})}\n"
            + f"- devDependencies: {scan.tech_stack.get('devDependencies', {})}\n"
            + f"- scripts: {scan.tech_stack.get('scripts', {})}\n"
            + "\n## Coding Conventions\n"
            + f"- {scan.coding_conventions}\n"
        )

    def _render_spec(self, story: ParsedStory) -> str:
        ac_lines = "\n".join(f"{ac.number}. {ac.text}" for ac in story.acceptance_criteria)
        return (
            "# spec.md\n\n"
            "Generated using /speckit.spec\n\n"
            f"- US ID: {story.us_id}\n"
            f"- Title: {story.title}\n"
            f"- Description: {story.description}\n\n"
            "## Acceptance Criteria\n"
            f"{ac_lines}\n"
        )

    def _render_spec_ac_section(self, story: ParsedStory) -> str:
        return "\n".join(f"{ac.number}. {ac.text}" for ac in story.acceptance_criteria) + "\n"

    def _render_plan(self, targets: list[ImplementationTarget]) -> str:
        rows = "\n".join(f"| {t.file} | {t.action} | {t.reason} |" for t in targets)
        return (
            "# plan.md\n\n"
            "Generated using /speckit.plan\n\n"
            "## Implementation Targets\n\n"
            "| File | Action | Reason |\n"
            "|------|--------|--------|\n"
            f"{rows}\n"
        )

    def _render_plan_targets_section(self, targets: list[ImplementationTarget]) -> str:
        rows = "\n".join(f"| {t.file} | {t.action} | {t.reason} |" for t in targets)
        return "| File | Action | Reason |\n|------|--------|--------|\n" + rows + "\n"

    def _render_tasks(self, story: ParsedStory, targets: list[ImplementationTarget]) -> str:
        target_map = [t.file for t in targets]
        lines = ["# tasks.md", "", "Generated using /speckit.tasks", ""]
        for ac in story.acceptance_criteria:
            ref_file = target_map[(ac.number - 1) % len(target_map)] if target_map else "N/A"
            action = next((t.action for t in targets if t.file == ref_file), "MODIFY")
            action_text = (
                f"Modify existing file {ref_file} in place" if action == "MODIFY" else f"Create new file {ref_file}"
            )
            lines.append(f"- [ ] AC #{ac.number}: {ac.text}")
            lines.append(f"  - {action_text}")
        return "\n".join(lines) + "\n"

    def _render_feature_plan(
        self,
        story: ParsedStory,
        targets: list[ImplementationTarget],
        requirement_prompt: str,
        constitution_text: str,
    ) -> str:
        ac_lines = "\n".join(f"{ac.number}. {ac.text}" for ac in story.acceptance_criteria)
        rows = "\n".join(f"| {t.file} | {t.action} | {t.reason} |" for t in targets)
        return (
            "# plan.md\n\n"
            "Generated using /speckit.plan\n\n"
            "## Requirement Prompt\n\n"
            f"{requirement_prompt.strip()}\n\n"
            "## Constitution\n\n"
            f"{(constitution_text.strip() or 'No constitution content available.')}\n\n"
            "## Acceptance Criteria\n"
            f"{ac_lines}\n\n"
            "## Implementation Targets\n\n"
            "| File | Action | Reason |\n"
            "|------|--------|--------|\n"
            f"{rows}\n"
        )

    def _render_feature_spec(self, story: ParsedStory, requirement_prompt: str, constitution_text: str) -> str:
        ac_lines = "\n".join(f"{ac.number}. {ac.text}" for ac in story.acceptance_criteria)
        constitution_block = constitution_text.strip() or "No constitution content available."
        return (
            "# spec.md\n\n"
            "Generated using /speckit.spec\n\n"
            "## Requirement Prompt\n\n"
            f"{requirement_prompt.strip()}\n\n"
            "## Constitution\n\n"
            f"{constitution_block}\n\n"
            "## User Story\n\n"
            f"- US ID: {story.us_id}\n"
            f"- Title: {story.title}\n"
            f"- Description: {story.description}\n\n"
            "## Acceptance Criteria\n"
            f"{ac_lines}\n"
        )

    def _render_feature_constitution(self, scan: ProjectScan, requirement_prompt: str) -> str:
        return (
            "# constitution.md\n\n"
            "Generated using /speckit.constitution\n\n"
            "## Requirement Prompt\n\n"
            f"{requirement_prompt.strip()}\n\n"
            + self._render_constitution(scan)
        )

    def _render_feature_tasks(
        self,
        story: ParsedStory,
        targets: list[ImplementationTarget],
        requirement_prompt: str,
        constitution_text: str,
    ) -> str:
        target_map = [t.file for t in targets]
        lines = [
            "# tasks.md",
            "",
            "Generated using /speckit.tasks",
            "",
            "## Requirement Prompt",
            "",
            requirement_prompt.strip(),
            "",
            "## Constitution",
            "",
            (constitution_text.strip() or "No constitution content available."),
            "",
            "## Tasks by Acceptance Criteria",
            "",
        ]
        for ac in story.acceptance_criteria:
            ref_file = target_map[(ac.number - 1) % len(target_map)] if target_map else "N/A"
            action = next((t.action for t in targets if t.file == ref_file), "MODIFY")
            action_text = (
                f"Modify existing file {ref_file} in place" if action == "MODIFY" else f"Create new file {ref_file}"
            )
            lines.append(f"- [ ] T{ac.number:03d} Implement AC #{ac.number}: {ac.text}")
            lines.append(f"  - {action_text}")
            lines.append("  - Add or update tests for this acceptance criterion")
        return "\n".join(lines) + "\n"

    def _render_checklist(self, story: ParsedStory) -> str:
        lines = ["# checklist.md", "", "- [ ] AC parsed", "- [ ] Project scanned", "- [ ] Spec files generated"]
        for ac in story.acceptance_criteria:
            lines.append(f"- [ ] AC #{ac.number} addressed")
        return "\n".join(lines) + "\n"

    def _render_keyword_file(self, name: str, story: ParsedStory) -> str:
        lines = [f"# {name}", "", f"## Updated {_timestamp()}", ""]
        for ac in story.acceptance_criteria:
            lines.append(f"- AC #{ac.number}: {ac.text}")
        return "\n".join(lines) + "\n"

    def _needs_clarification(self, story: ParsedStory) -> bool:
        return any(("tbd" in ac.text.lower() or "?" in ac.text) for ac in story.acceptance_criteria)

    def generate_specs(self, project_root: Path, story: ParsedStory, scan: ProjectScan) -> dict:
        specs_dir = self.specs_dir(project_root, story.us_id)
        targets = self._derive_targets(story, scan)

        constitution = specs_dir / "constitution.md"
        spec = specs_dir / "spec.md"
        plan = specs_dir / "plan.md"
        tasks = specs_dir / "tasks.md"
        checklist = specs_dir / "checklist.md"

        self._write_smart(constitution, self._render_constitution(scan))
        if spec.exists():
            self._write_smart(
                spec,
                self._render_spec_ac_section(story),
                section_mode="replace_section",
                section_name="Acceptance Criteria",
            )
        else:
            self._write_smart(spec, self._render_spec(story))

        if plan.exists():
            self._write_smart(
                plan,
                self._render_plan_targets_section(targets),
                section_mode="replace_section",
                section_name="Implementation Targets",
            )
        else:
            self._write_smart(plan, self._render_plan(targets))

        self._write_smart(tasks, self._render_tasks(story, targets), section_mode="append_timestamped")
        self._write_smart(checklist, self._render_checklist(story), section_mode="append_timestamped")

        ac_blob = " ".join(ac.text.lower() for ac in story.acceptance_criteria)
        optional_files = []

        keyword_map = {
            "api-contracts.md": ["api", "rest", "endpoint", "request", "response"],
            "data-model.md": ["database", "schema", "model", "entity", "table"],
            "test-scenarios.md": ["test", "qa", "validation", "edge case"],
            "ux-flows.md": ["ui", "screen", "page", "navigation", "user flow"],
        }
        for filename, keywords in keyword_map.items():
            if any(k in ac_blob for k in keywords):
                file_path = specs_dir / filename
                self._write_smart(file_path, self._render_keyword_file(filename, story))
                optional_files.append(filename)

        if self._needs_clarification(story):
            self._write_smart(specs_dir / "clarification.md", self._render_keyword_file("clarification.md", story))
            optional_files.append("clarification.md")

        return {
            "specs_dir": str(specs_dir),
            "targets": [t.model_dump() for t in targets],
            "optional_files": optional_files,
        }

    def _files_from_prompt(self, requirement_prompt: str) -> list[str]:
        prompt = (requirement_prompt or "").lower()
        requested = set(re.findall(r"[a-z0-9_-]+\.md", prompt))

        if "all .md" in prompt or "all md" in prompt or "all markdown" in prompt:
            return list(self._ALL_SUPPORTED_MD_FILES)

        if requested:
            normalized = []
            for file_name in requested:
                if file_name in self._ALL_SUPPORTED_MD_FILES:
                    normalized.append(file_name)
            if normalized:
                return sorted(set(normalized))

        # prompt keywords
        keyword_map = {
            "constitution": "constitution.md",
            "spec": "spec.md",
            "plan": "plan.md",
            "task": "tasks.md",
            "checklist": "checklist.md",
            "clarification": "clarification.md",
            "api-contract": "api-contracts.md",
            "api contract": "api-contracts.md",
            "data model": "data-model.md",
            "test scenario": "test-scenarios.md",
            "test-scenarios": "test-scenarios.md",
            "ux flow": "ux-flows.md",
            "ux-flows": "ux-flows.md",
        }

        inferred: list[str] = []
        for keyword, file_name in keyword_map.items():
            if keyword in prompt:
                inferred.append(file_name)

        if inferred:
            return sorted(set(inferred))

        # fallback: minimum default files
        return ["spec.md", "plan.md", "tasks.md"]

    def generate_specs_from_prompt(
        self,
        project_root: Path,
        story: ParsedStory,
        scan: ProjectScan,
        requirement_prompt: str,
    ) -> dict:
        specs_dir = self.specs_dir(project_root, story.us_id)
        targets = self._derive_targets(story, scan)
        requested_files = self._files_from_prompt(requirement_prompt)

        for file_name in requested_files:
            file_path = specs_dir / file_name

            if file_name == "constitution.md":
                self._write_smart(file_path, self._render_constitution(scan))
            elif file_name == "spec.md":
                if file_path.exists():
                    self._write_smart(
                        file_path,
                        self._render_spec_ac_section(story),
                        section_mode="replace_section",
                        section_name="Acceptance Criteria",
                    )
                else:
                    self._write_smart(file_path, self._render_spec(story))
            elif file_name == "plan.md":
                if file_path.exists():
                    self._write_smart(
                        file_path,
                        self._render_plan_targets_section(targets),
                        section_mode="replace_section",
                        section_name="Implementation Targets",
                    )
                else:
                    self._write_smart(file_path, self._render_plan(targets))
            elif file_name == "tasks.md":
                self._write_smart(file_path, self._render_tasks(story, targets), section_mode="append_timestamped")
            elif file_name == "checklist.md":
                self._write_smart(file_path, self._render_checklist(story), section_mode="append_timestamped")
            else:
                self._write_smart(file_path, self._render_keyword_file(file_name, story), section_mode="append_timestamped")

        return {
            "specs_dir": str(specs_dir),
            "targets": [t.model_dump() for t in targets],
            "requested_files": requested_files,
        }

    def write_feature_plan_and_tasks(
        self,
        feature_dir: Path,
        story: ParsedStory,
        scan: ProjectScan,
        requirement_prompt: str,
    ) -> dict:
        feature_dir.mkdir(parents=True, exist_ok=True)
        targets = self._derive_targets(story, scan)

        plan_file = feature_dir / "plan.md"
        tasks_file = feature_dir / "tasks.md"
        spec_file = feature_dir / "spec.md"
        constitution_file = feature_dir / "constitution.md"
        constitution_text = ""
        if constitution_file.exists():
            constitution_text = constitution_file.read_text(encoding="utf-8", errors="ignore")

        constitution_file.write_text(
            self._render_feature_constitution(scan, requirement_prompt),
            encoding="utf-8",
        )
        constitution_text = constitution_file.read_text(encoding="utf-8", errors="ignore")

        spec_file.write_text(
            self._render_feature_spec(story, requirement_prompt, constitution_text),
            encoding="utf-8",
        )
        plan_file.write_text(
            self._render_feature_plan(story, targets, requirement_prompt, constitution_text),
            encoding="utf-8",
        )
        tasks_file.write_text(
            self._render_feature_tasks(story, targets, requirement_prompt, constitution_text),
            encoding="utf-8",
        )

        return {
            "feature_dir": str(feature_dir),
            "targets": [t.model_dump() for t in targets],
            "files": ["constitution.md", "spec.md", "plan.md", "tasks.md"],
        }

    def parse_plan_targets(self, plan_content: str) -> list[ImplementationTarget]:
        rows = []
        for line in plan_content.splitlines():
            if not line.strip().startswith("|"):
                continue
            if "File" in line and "Action" in line and "Reason" in line:
                continue
            if set(line.replace("|", "").strip()) <= {"-"}:
                continue
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) != 3:
                continue
            file, action, reason = parts
            if action not in {"MODIFY", "CREATE"}:
                continue
            rows.append(ImplementationTarget(file=file, action=action, reason=reason))
        return rows
