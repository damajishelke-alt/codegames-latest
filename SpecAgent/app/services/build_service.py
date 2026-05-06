from __future__ import annotations

import re
import subprocess
import shutil
from pathlib import Path


class BuildService:
    ts_error_re = re.compile(r"^(.*)\((\d+),(\d+)\):\s+error\s+(TS\d+):\s+(.*)$")

    @staticmethod
    def _resolve_tsc_command(project_root: Path) -> list[str] | None:
        local_bin = project_root / "node_modules" / ".bin"
        local_tsc_cmd = local_bin / "tsc.cmd"
        local_tsc = local_bin / "tsc"

        if local_tsc_cmd.exists():
            return [str(local_tsc_cmd), "--noEmit"]
        if local_tsc.exists():
            return [str(local_tsc), "--noEmit"]

        for npx_name in ["npx.cmd", "npx"]:
            npx = shutil.which(npx_name)
            if npx:
                return [npx, "tsc", "--noEmit"]

        for npm_name in ["npm.cmd", "npm"]:
            npm = shutil.which(npm_name)
            if npm:
                return [npm, "exec", "--", "tsc", "--noEmit"]

        return None

    def verify_typescript(self, project_root: Path) -> list[dict]:
        command = self._resolve_tsc_command(project_root)
        if command is None:
            return [
                {
                    "file": "tooling",
                    "line": 0,
                    "error_code": "ENV0001",
                    "message": "TypeScript check skipped: Node tooling not found (missing npx/npm/tsc).",
                }
            ]

        try:
            process = subprocess.run(
                command,
                cwd=str(project_root),
                capture_output=True,
                text=True,
            )
        except FileNotFoundError:
            return [
                {
                    "file": "tooling",
                    "line": 0,
                    "error_code": "ENV0002",
                    "message": f"TypeScript check failed to start command: {' '.join(command)}",
                }
            ]

        output = (process.stdout or "") + "\n" + (process.stderr or "")
        errors = []
        for line in output.splitlines():
            m = self.ts_error_re.match(line.strip())
            if not m:
                continue
            file, line_no, _col, code, msg = m.groups()
            errors.append(
                {
                    "file": file.replace("\\", "/"),
                    "line": int(line_no),
                    "error_code": code,
                    "message": msg,
                }
            )
        return errors
