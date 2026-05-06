from __future__ import annotations

import re
import subprocess
from pathlib import Path


class BuildService:
    ts_error_re = re.compile(r"^(.*)\((\d+),(\d+)\):\s+error\s+(TS\d+):\s+(.*)$")

    def verify_typescript(self, project_root: Path) -> list[dict]:
        process = subprocess.run(
            ["npx", "tsc", "--noEmit"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
        )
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
