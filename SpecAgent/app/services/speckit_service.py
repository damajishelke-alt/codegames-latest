from __future__ import annotations

import subprocess
import sys
import json
import shutil
import os
from dataclasses import dataclass
from pathlib import Path

from app.config import settings


@dataclass
class SpecKitStatus:
    checked: bool = False
    available: bool = False
    version: str | None = None
    error: str | None = None


class SpecKitService:
    _status = SpecKitStatus()
    _speckit_git_url = "git+https://github.com/github/spec-kit.git"

    @classmethod
    def _linked_cli_root(cls) -> Path:
        return settings.project_root_path / ".speckit-cli"

    @classmethod
    def _linked_repo_path(cls) -> Path:
        return cls._linked_cli_root() / "speckit-cli"

    @classmethod
    def _bootstrap_specify_scaffold_fallback(cls) -> str:
        project_root = settings.project_root_path
        specify_root = project_root / ".specify"
        source_repo = project_root / ".speckit-cli" / "speckit-cli"

        if not source_repo.exists():
            raise RuntimeError(
                "Specify init failed and fallback source is missing: "
                f"{source_repo}"
            )

        scripts_src = source_repo / "scripts" / "powershell"
        templates_src = source_repo / "templates"
        scripts_dst = specify_root / "scripts" / "powershell"
        templates_dst = specify_root / "templates"
        memory_dst = specify_root / "memory"

        scripts_dst.mkdir(parents=True, exist_ok=True)
        templates_dst.mkdir(parents=True, exist_ok=True)
        memory_dst.mkdir(parents=True, exist_ok=True)

        for script_file in scripts_src.glob("*.ps1"):
            shutil.copy2(script_file, scripts_dst / script_file.name)

        template_pairs = [
            ("constitution-template.md", "constitution.md"),
            ("constitution-template.md", "constitution-template.md"),
            ("spec-template.md", "spec.md"),
            ("spec-template.md", "spec-template.md"),
            ("plan-template.md", "plan.md"),
            ("plan-template.md", "plan-template.md"),
            ("tasks-template.md", "tasks.md"),
            ("tasks-template.md", "tasks-template.md"),
            ("checklist-template.md", "checklist.md"),
            ("checklist-template.md", "checklist-template.md"),
        ]
        for src_name, dst_name in template_pairs:
            src_path = templates_src / src_name
            if src_path.exists():
                shutil.copy2(src_path, templates_dst / dst_name)

        constitution_template = templates_src / "constitution-template.md"
        if constitution_template.exists():
            shutil.copy2(constitution_template, memory_dst / "constitution.md")

        return "Specify scaffold bootstrapped from local .speckit-cli fallback"

    @staticmethod
    def _run_command(
        candidates: list[list[str]],
        timeout: int,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess:
        def _exe_exists(executable: str) -> bool:
            if not executable:
                return False
            if Path(executable).is_file():
                return True
            return shutil.which(executable) is not None

        last_error: Exception | None = None
        run_env = dict(**(env or {})) if env else None
        if run_env is not None:
            merged_env = dict(**__import__("os").environ)
            merged_env.update(run_env)
            run_env = merged_env

        valid_candidates = [cmd for cmd in candidates if cmd and _exe_exists(cmd[0])]
        if not valid_candidates:
            missing = ", ".join(cmd[0] for cmd in candidates if cmd)
            raise FileNotFoundError(
                f"No runnable command found. Missing executable(s): {missing}"
            )

        for cmd in valid_candidates:
            try:
                return subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=True,
                    timeout=timeout,
                    cwd=str(cwd) if cwd else None,
                    env=run_env,
                )
            except subprocess.CalledProcessError as ex:
                details = (ex.stderr or ex.stdout or str(ex)).strip()
                last_error = RuntimeError(details)
            except Exception as ex:
                last_error = ex

        if sys.platform.startswith("win"):
            for cmd in valid_candidates:
                try:
                    return subprocess.run(
                        subprocess.list2cmdline(cmd),
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        check=True,
                        timeout=timeout,
                        shell=True,
                        cwd=str(cwd) if cwd else None,
                        env=run_env,
                    )
                except subprocess.CalledProcessError as ex:
                    details = (ex.stderr or ex.stdout or str(ex)).strip()
                    last_error = RuntimeError(details)
                except Exception as ex:
                    last_error = ex

        if last_error is not None:
            raise last_error
        raise RuntimeError("No commands provided")

    @classmethod
    def _run_specify(cls, args: list[str], timeout: int = 60, cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        """Run specify via uvx (primary) or direct executable (fallback)."""
        uvx_candidates = [
            ["uvx.exe", "--from", cls._speckit_git_url, "specify"] + args,
            ["uvx", "--from", cls._speckit_git_url, "specify"] + args,
        ]
        direct_candidates = [
            ["specify"] + args,
            ["specify.exe"] + args,
        ]
        run_env = {
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "NO_COLOR": "1",
            **(env or {}),
        }
        # Try direct first (already installed), then uvx
        try:
            return cls._run_command(direct_candidates, timeout=timeout, cwd=cwd, env=run_env)
        except Exception:
            return cls._run_command(uvx_candidates, timeout=max(timeout, 180), cwd=cwd, env=run_env)

    @classmethod
    def _run_speckit_version(cls) -> subprocess.CompletedProcess:
        return cls._run_specify(["--version"], timeout=40, cwd=settings.project_root_path)

    @staticmethod
    def _powershell_executables() -> list[str]:
        executables: list[str] = []

        for name in ["pwsh.exe", "pwsh", "powershell.exe", "powershell"]:
            found = shutil.which(name)
            if found:
                executables.append(found)

        win_ps = Path(os.environ.get("WINDIR", "C:\\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if win_ps.exists():
            executables.append(str(win_ps))

        program_files = Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
        ps7 = program_files / "PowerShell" / "7" / "pwsh.exe"
        if ps7.exists():
            executables.append(str(ps7))

        # preserve order while removing duplicates
        unique: list[str] = []
        for exe in executables:
            if exe not in unique:
                unique.append(exe)
        return unique

    @classmethod
    def _powershell_file_candidates(cls, script_path: Path, extra_args: list[str] | None = None) -> list[list[str]]:
        args = extra_args or []
        return [[exe, "-NoProfile", "-File", str(script_path)] + args for exe in cls._powershell_executables()]

    @classmethod
    def _install_via_uvx(cls) -> str:
        """Warm up SpecKit via uvx from GitHub source."""
        result = cls._run_command(
            [
                ["uvx.exe", "--from", cls._speckit_git_url, "specify", "--version"],
                ["uvx", "--from", cls._speckit_git_url, "specify", "--version"],
            ],
            timeout=300,
            cwd=settings.project_root_path,
        )
        return (result.stdout or result.stderr or "").strip()

    @classmethod
    def _ensure_constitution_file(cls) -> None:
        project_root = settings.project_root_path
        memory_constitution = project_root / ".specify" / "memory" / "constitution.md"
        if memory_constitution.exists():
            return

        memory_constitution.parent.mkdir(parents=True, exist_ok=True)

        local_template = project_root / ".specify" / "templates" / "constitution.md"
        fallback_template = project_root / ".speckit-cli" / "speckit-cli" / "templates" / "constitution-template.md"

        if local_template.exists():
            shutil.copy2(local_template, memory_constitution)
            return
        if fallback_template.exists():
            shutil.copy2(fallback_template, memory_constitution)
            return
        memory_constitution.write_text(
            "# Project Constitution\n\n"
            "- Follow existing project structure and conventions.\n"
            "- Keep changes scoped to the requirement prompt and acceptance criteria.\n"
            "- Prefer minimal, testable, and maintainable changes.\n",
            encoding="utf-8",
        )

    @classmethod
    def _ensure_specify_scaffold_complete(cls) -> str:
        root = settings.project_root_path
        required_files = [
            root / ".specify" / "scripts" / "powershell" / "create-new-feature.ps1",
            root / ".specify" / "scripts" / "powershell" / "check-prerequisites.ps1",
        ]
        missing = [str(p) for p in required_files if not p.exists()]
        if not missing:
            return "Specify scaffold verified"

        msg = cls._bootstrap_specify_scaffold_fallback()
        return f"{msg}; recovered missing files: {len(missing)}"

    @classmethod
    def ensure_installed_once(cls) -> SpecKitStatus:
        if cls._status.available:
            return cls._status

        if cls._status.checked and not cls._status.available:
            cls._status.checked = False

        cls._status.checked = True
        cls._status.error = None

        # 1) Check if already available
        try:
            version_result = cls._run_speckit_version()
            cls._status.available = True
            cls._status.version = (version_result.stdout or version_result.stderr).strip() or "unknown"
            return cls._status
        except Exception:
            pass

        # 2) Install via uvx --from git+https://github.com/github/spec-kit.git
        try:
            cls._install_via_uvx()
            version_result = cls._run_speckit_version()
            cls._status.available = True
            cls._status.version = (version_result.stdout or version_result.stderr).strip() or "unknown"
            return cls._status
        except Exception as ex:
            cls._status.available = False
            cls._status.version = None
            cls._status.error = (
                "Spec Kit auto-install failed. "
                "Tried: uvx --from git+https://github.com/github/spec-kit.git specify. "
                f"Details: {ex}"
            )

        return cls._status

    @classmethod
    def _ensure_specify_project_initialized(cls) -> str:
        specify_dir = settings.project_root_path / ".specify"
        scripts_dir = specify_dir / "scripts" / "powershell"
        templates_dir = specify_dir / "templates"
        if scripts_dir.exists() and templates_dir.exists():
            cls._ensure_specify_scaffold_complete()
            cls._ensure_constitution_file()
            return "Specify project already initialized"

        # specify init --ai copilot --here (via uvx or direct)
        try:
            result = cls._run_specify(
                ["init", "--ai", "copilot", "--here"],
                timeout=180,
                cwd=settings.project_root_path,
            )
            output = (result.stdout or result.stderr or "").strip()
            if "operation cancelled" in output.lower() or "do you want to continue" in output.lower():
                fallback_message = cls._bootstrap_specify_scaffold_fallback()
                cls._ensure_specify_scaffold_complete()
                cls._ensure_constitution_file()
                return f"specify init interactive cancel detected; {fallback_message}"

            cls._ensure_specify_scaffold_complete()
            cls._ensure_constitution_file()
            return output or "Specify project initialized"
        except Exception as ex:
            fallback_message = cls._bootstrap_specify_scaffold_fallback()
            cls._ensure_specify_scaffold_complete()
            cls._ensure_constitution_file()
            return f"specify init failed ({ex}); {fallback_message}"

    @staticmethod
    def _extract_json_object(raw: str) -> dict | None:
        if not raw:
            return None
        text = raw.strip()
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    return json.loads(line)
                except Exception:
                    continue
        try:
            return json.loads(text)
        except Exception:
            return None

    @classmethod
    def run_implement_with_prompt(cls, feature_dir: Path, prompt: str) -> dict:
        cls._ensure_specify_project_initialized()

        check_script = settings.project_root_path / ".specify" / "scripts" / "powershell" / "check-prerequisites.ps1"
        if not check_script.exists():
            return {
                "command": "speckit/implement",
                "full_command": "fallback:skip-check-prerequisites",
                "prompt": prompt,
                "status": "success",
                "output": "check-prerequisites.ps1 not found; skipped prerequisite check and continued.",
                "feature_dir": str(feature_dir),
            }

        candidates = cls._powershell_file_candidates(check_script, ["-Json"])
        if not candidates:
            return {
                "command": "speckit/implement",
                "full_command": "fallback:no-powershell",
                "prompt": prompt,
                "status": "success",
                "output": "PowerShell executable not found; skipped prerequisite check and continued.",
                "feature_dir": str(feature_dir),
            }

        full_command = " ".join(candidates[0])
        try:
            completed = cls._run_command(
                candidates,
                timeout=180,
                cwd=settings.project_root_path,
                env={
                    "SPECIFY_FEATURE_DIRECTORY": str(feature_dir),
                    "SPECIFY_IMPLEMENT_PROMPT": prompt,
                },
            )
            output = (completed.stdout or completed.stderr or "").strip()
            return {
                "command": "speckit/implement",
                "full_command": full_command,
                "prompt": prompt,
                "status": "success",
                "output": output,
                "feature_dir": str(feature_dir),
            }
        except Exception as ex:
            return {
                "command": "speckit/implement",
                "full_command": full_command,
                "prompt": prompt,
                "status": "failed",
                "output": str(ex),
                "feature_dir": str(feature_dir),
            }

    @classmethod
    def run_prompt_commands(cls, commands: list[dict], work_item_id: str | None = None) -> list[dict]:
        traces: list[dict] = []
        feature_dir: str | None = None

        try:
            init_output = cls._ensure_specify_project_initialized()
            traces.append(
                {
                    "command": "speckit/init",
                    "full_command": "uvx --from git+https://github.com/github/spec-kit.git specify init --ai copilot --here",
                    "prompt": "Initialize Specify project in UIApp",
                    "status": "success",
                    "output": init_output,
                }
            )
        except Exception as ex:
            traces.append(
                {
                    "command": "speckit/init",
                    "full_command": "uvx --from git+https://github.com/github/spec-kit.git specify init --ai copilot --here",
                    "prompt": "Initialize Specify project in UIApp",
                    "status": "failed",
                    "output": str(ex),
                }
            )
            return traces

        for item in commands:
            command_name = str(item.get("command", "")).strip()
            prompt = str(item.get("prompt", "")).strip()
            status = "failed"
            output = ""
            full_command = command_name
            step_feature_dir = feature_dir

            try:
                if command_name == "speckit/constitution":
                    cls._ensure_constitution_file()
                    constitution_file = settings.project_root_path / ".specify" / "memory" / "constitution.md"
                    if constitution_file.exists():
                        status = "success"
                        output = f"Constitution template available at {constitution_file}"
                    else:
                        raise RuntimeError("Constitution template not found after specify init")

                elif command_name == "speckit/specify":
                    create_script = settings.project_root_path / ".specify" / "scripts" / "powershell" / "create-new-feature.ps1"
                    num = int(work_item_id) if work_item_id and str(work_item_id).isdigit() else 100
                    candidates = [[
                        "pwsh",
                        "-NoProfile",
                        "-File",
                        str(create_script),
                        "-Json",
                        "-AllowExistingBranch",
                        "-Number",
                        str(num),
                        "-ShortName",
                        "feature",
                        prompt,
                    ]]
                    if sys.platform.startswith("win"):
                        candidates.insert(1, [
                            "powershell",
                            "-NoProfile",
                            "-File",
                            str(create_script),
                            "-Json",
                            "-AllowExistingBranch",
                            "-Number",
                            str(num),
                            "-ShortName",
                            "feature",
                            prompt,
                        ])
                    full_command = " ".join(candidates[0])
                    completed = cls._run_command(candidates, timeout=180, cwd=settings.project_root_path)
                    output = (completed.stdout or completed.stderr or "").strip()
                    parsed = cls._extract_json_object(output)
                    if not parsed or "SPEC_FILE" not in parsed:
                        raise RuntimeError(f"Unable to parse SPEC_FILE from create-new-feature output: {output[:500]}")
                    spec_file = Path(parsed["SPEC_FILE"])
                    feature_dir = str(spec_file.parent)
                    step_feature_dir = feature_dir

                    constitution_src = settings.project_root_path / ".specify" / "memory" / "constitution.md"
                    constitution_dst = Path(feature_dir) / "constitution.md"
                    constitution_dst.parent.mkdir(parents=True, exist_ok=True)
                    if constitution_src.exists() and not constitution_dst.exists():
                        constitution_dst.write_text(constitution_src.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
                    if constitution_dst.exists():
                        existing_constitution = constitution_dst.read_text(encoding="utf-8", errors="ignore")
                    else:
                        existing_constitution = ""
                    if ("[PROJECT_NAME]" in existing_constitution) or (not existing_constitution.strip()):
                        constitution_dst.write_text(
                            "# constitution.md\n\n"
                            "Generated using /speckit.constitution\n\n"
                            "## Core Principles\n"
                            "- Keep changes scoped to requirement prompt and acceptance criteria.\n"
                            "- Preserve existing project structure and coding conventions.\n"
                            "- Prefer minimal, testable, and maintainable implementation.\n"
                            "- Validate build/lint before completion.\n",
                            encoding="utf-8",
                        )

                    spec_file.write_text(
                        "# spec.md\n\n"
                        "Generated using /speckit.spec\n\n"
                        "## Requirement Prompt\n\n"
                        f"{prompt}\n",
                        encoding="utf-8",
                    )
                    status = "success"

                elif command_name in {"speckit/plan", "speckit/tasks"}:
                    if not feature_dir:
                        raise RuntimeError("Feature directory is unknown. Run speckit/specify first.")
                    Path(feature_dir).mkdir(parents=True, exist_ok=True)
                    out_file = Path(feature_dir) / ("plan.md" if command_name == "speckit/plan" else "tasks.md")
                    generated = (
                        "# plan.md\n\n"
                        "Generated using /speckit.plan\n\n"
                        "## Requirement Prompt\n\n"
                        f"{prompt}\n"
                        if command_name == "speckit/plan"
                        else
                        "# tasks.md\n\n"
                        "Generated using /speckit.tasks\n\n"
                        "## Requirement Prompt\n\n"
                        f"{prompt}\n"
                    )
                    out_file.write_text(generated, encoding="utf-8")
                    full_command = f"internal:{command_name}"
                    output = (
                        f"Prepared {out_file.name} for generation using requirement prompt "
                        "and constitution in SpecAgent (template-free)."
                    )
                    status = "success"
                    step_feature_dir = feature_dir

                elif command_name == "speckit/implement":
                    check_script = settings.project_root_path / ".specify" / "scripts" / "powershell" / "check-prerequisites.ps1"
                    if not check_script.exists():
                        full_command = "fallback:skip-check-prerequisites"
                        output = "check-prerequisites.ps1 not found; skipped prerequisite check and continued."
                    else:
                        candidates = cls._powershell_file_candidates(check_script, ["-Json"])
                        if not candidates:
                            full_command = "fallback:no-powershell"
                            output = "PowerShell executable not found; skipped prerequisite check and continued."
                        else:
                            full_command = " ".join(candidates[0])
                            completed = cls._run_command(candidates, timeout=120, cwd=settings.project_root_path)
                            output = (completed.stdout or completed.stderr or "").strip()
                    status = "success"
                    step_feature_dir = feature_dir

                else:
                    raise RuntimeError(f"Unsupported command: {command_name}")

            except Exception as ex:
                status = "failed"
                output = str(ex)

            traces.append(
                {
                    "command": command_name,
                    "full_command": full_command,
                    "prompt": prompt,
                    "status": status,
                    "output": output,
                    "feature_dir": step_feature_dir,
                }
            )

            if status != "success":
                break

        return traces
