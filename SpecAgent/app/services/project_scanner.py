import json
import re
from pathlib import Path
from app.models.schemas import ProjectScan


SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".vite"}


class ProjectScanner:
    def _iter_files(self, root: Path):
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            yield path

    def _scan_src_files(self, project_root: Path) -> list[Path]:
        src = project_root / "src"
        if not src.exists():
            return []
        return [p for p in self._iter_files(src)]

    def _extract_components(self, files: list[Path]) -> list[str]:
        names = set()
        regexes = [
            re.compile(r"export\s+default\s+function\s+([A-Z][A-Za-z0-9_]*)"),
            re.compile(r"export\s+function\s+([A-Z][A-Za-z0-9_]*)"),
            re.compile(r"const\s+([A-Z][A-Za-z0-9_]*)\s*=.*?export\s+default", re.DOTALL),
            re.compile(r"export\s+default\s+([A-Z][A-Za-z0-9_]*)"),
        ]
        for file in files:
            if file.suffix != ".tsx":
                continue
            content = file.read_text(encoding="utf-8", errors="ignore")
            for rx in regexes:
                for m in rx.findall(content):
                    names.add(m if isinstance(m, str) else m[0])
        return sorted(names)

    def _extract_css_tokens(self, files: list[Path]) -> list[str]:
        tokens = set()
        rx = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:")
        for file in files:
            if file.suffix != ".css":
                continue
            content = file.read_text(encoding="utf-8", errors="ignore")
            for match in rx.findall(content):
                tokens.add(match)
        return sorted(tokens)

    def _extract_routes(self, files: list[Path]) -> list[str]:
        routes = set()
        rx_path_prop = re.compile(r"path\s*[:=]\s*[\"\']([^\"\']+)[\"\']")
        for file in files:
            lower = file.name.lower()
            if "route" not in lower and "router" not in lower:
                continue
            if file.suffix not in {".ts", ".tsx", ".js", ".jsx"}:
                continue
            content = file.read_text(encoding="utf-8", errors="ignore")
            for r in rx_path_prop.findall(content):
                routes.add(r)
        return sorted(routes)

    def _read_json(self, path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return {}

    def _collect_conventions(self, project_root: Path) -> dict:
        data: dict[str, dict | str] = {}
        eslintrc = project_root / ".eslintrc"
        eslintrc_json = project_root / ".eslintrc.json"
        eslint_config = project_root / "eslint.config.js"
        tsconfig = project_root / "tsconfig.json"

        if eslintrc.exists():
            data[".eslintrc"] = eslintrc.read_text(encoding="utf-8", errors="ignore")
        if eslintrc_json.exists():
            data[".eslintrc.json"] = self._read_json(eslintrc_json)
        if eslint_config.exists():
            data["eslint.config.js"] = eslint_config.read_text(encoding="utf-8", errors="ignore")
        if tsconfig.exists():
            data["tsconfig.json"] = self._read_json(tsconfig)
        return data

    def scan(self, project_root: Path) -> ProjectScan:
        files = self._scan_src_files(project_root)
        all_files_rel = [str(p.relative_to(project_root)).replace("\\", "/") for p in self._iter_files(project_root)]
        package_json = self._read_json(project_root / "package.json")
        tech_stack = {
            "dependencies": package_json.get("dependencies", {}),
            "devDependencies": package_json.get("devDependencies", {}),
            "scripts": package_json.get("scripts", {}),
        }
        return ProjectScan(
            project_root=str(project_root),
            file_paths=sorted(all_files_rel),
            components=self._extract_components(files),
            css_tokens=self._extract_css_tokens(files),
            routes=self._extract_routes(files),
            tech_stack=tech_stack,
            coding_conventions=self._collect_conventions(project_root),
        )

    def tree(self, project_root: Path) -> list[str]:
        return [str(p.relative_to(project_root)).replace("\\", "/") for p in self._iter_files(project_root)]
