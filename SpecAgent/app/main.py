from __future__ import annotations

from pathlib import Path
import re
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.schemas import StoryRequest, SpecFromOutputRequest, ParsedStory, AcceptanceCriterion
from app.services.story_service import StoryService
from app.services.project_scanner import ProjectScanner
from app.services.markdown_service import MarkdownService
from app.services.codegen_service import CodegenService
from app.services.build_service import BuildService
from app.services.rollback_service import RollbackService
from app.services.speckit_service import SpecKitService
from app.utils.ac_parser import parse_acceptance_criteria


app = FastAPI(title="SpecAgent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_origin_regex=r"^https?://((localhost|127\.0\.0\.1)|(10\.\d+\.\d+\.\d+)|(192\.168\.\d+\.\d+)|(172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)):\d+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
story_service = StoryService()
scanner = ProjectScanner()
markdown_service = MarkdownService()
codegen_service = CodegenService()
build_service = BuildService()
rollback_service = RollbackService()


CONSTITUTION_PROMPT = """Create the project constitution for this React + TypeScript + Vite project.

Principles:
- Frontend-only changes for UI features must stay under src.
- Backend files under agent must not be changed unless explicitly required.
- Existing routing behavior in src/main.tsx must be preserved unless the feature explicitly requires route changes.
- TypeScript must remain strict and avoid any.
- UI must be accessible with proper labels, ids, aria-invalid, and aria-describedby where validation is used.
- Forms must validate on blur and submit.
- Styling should follow the existing project visual language.
- No API calls or backend integration for frontend-only simulated features.
- Lint and build must pass before completion.
"""

SPECKIT_COMMAND_ORDER = [
    "speckit/constitution",
    "speckit/specify",
    "speckit/plan",
    "speckit/tasks",
    "speckit/implement",
]

EXPECTED_MARKDOWN_FILES = [
    "constitution.md",
    "spec.md",
    "plan.md",
    "tasks.md",
]

FINAL_VERIFICATION_COMMANDS = [
    "git diff -- src",
    "git diff -- agent",
    "npm run lint",
    "npm run build",
]


def _assert_expected_markdown_files(specs_dir: Path, expected_files: list[str]) -> list[str]:
    missing = [name for name in expected_files if not (specs_dir / name).exists()]
    return missing


def _project_root() -> Path:
    root = settings.project_root_path
    if not root.exists():
        raise HTTPException(status_code=400, detail=f"CODEGEN_PROJECT_ROOT does not exist: {root}")
    return root


def _specs_dir(root: Path, us_id: str) -> Path:
    return root / "specs" / us_id


def _story_from_output(payload: SpecFromOutputRequest) -> ParsedStory:
    text = payload.output_text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="output_text cannot be empty")

    us_id_match = re.search(r"Work\s*Item\s*ID\s*:\s*([^\n\r]+)", text, flags=re.IGNORECASE)
    title_match = re.search(r"Title\s*:\s*([^\n\r]+)", text, flags=re.IGNORECASE)
    ac_match = re.search(r"Acceptance\s*Criteria\s*:\s*([\s\S]*)$", text, flags=re.IGNORECASE)

    us_id = (payload.us_id or (us_id_match.group(1).strip() if us_id_match else "manual")).strip()
    title = (payload.title or (title_match.group(1).strip() if title_match else "Generated Specification")).strip()
    description = (payload.description or "Generated from UI output panel").strip()
    ac_block = (ac_match.group(1).strip() if ac_match else text).strip()

    parsed_items = parse_acceptance_criteria(ac_block)
    if not parsed_items:
        lines = [ln.strip() for ln in ac_block.splitlines() if ln.strip()]
        parsed_items = [{"number": i + 1, "text": ln} for i, ln in enumerate(lines)]

    if not parsed_items:
        raise HTTPException(status_code=400, detail="No acceptance criteria content found in output_text")

    criteria = [AcceptanceCriterion(number=item["number"], text=item["text"]) for item in parsed_items]
    return ParsedStory(us_id=us_id, title=title, description=description, acceptance_criteria=criteria)


def _find_feature_specs_dir(root: Path, us_id: str) -> Path:
    specs_root = root / "specs"
    direct = specs_root / us_id
    if direct.exists():
        return direct

    candidates = sorted(specs_root.glob(f"{us_id}-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if candidates:
        return candidates[0]

    raise HTTPException(
        status_code=400,
        detail=f"No specs directory found for work item {us_id}. Run GenerateSpec first.",
    )


def _build_implement_prompt_from_markdown(specs_dir: Path) -> str:
    md_files = sorted(specs_dir.rglob("*.md"))
    if not md_files:
        raise HTTPException(status_code=400, detail=f"No markdown files found in {specs_dir}")

    sections: list[str] = [
        "Use the following specification documents to implement code changes.",
        "Respect constitution constraints and implement plan/tasks exactly.",
    ]

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8", errors="ignore").strip()
        relative = md_file.relative_to(specs_dir)
        sections.append(f"\n# FILE: {relative}\n{content}")

    return "\n".join(sections)


def _acceptance_criteria_prompt(story: ParsedStory) -> str:
    return "\n".join(f"{ac.number}. {ac.text}" for ac in story.acceptance_criteria).strip()


def _mirror_feature_specs_as_usid_folder(root: Path, us_id: str, feature_specs_dir: Path) -> Path:
    target = root / "specs" / us_id
    target.mkdir(parents=True, exist_ok=True)

    for md_file in feature_specs_dir.rglob("*.md"):
        rel = md_file.relative_to(feature_specs_dir)
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md_file.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")

    return target


@app.on_event("startup")
async def startup_checks():
    return None


@app.post("/parse-ac")
async def parse_ac(payload: StoryRequest):
    try:
        parsed = await story_service.fetch_and_parse(payload.project_name, payload.us_id)
        return parsed.model_dump()
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.post("/generate-specs")
async def generate_specs(payload: StoryRequest):
    root = _project_root()
    sk = SpecKitService.ensure_installed_once()
    if not sk.available:
        raise HTTPException(status_code=500, detail=sk.error)

    try:
        story = await story_service.fetch_and_parse(payload.project_name, payload.us_id)
        scan = scanner.scan(root)
        spec_result = markdown_service.generate_specs(root, story, scan)
        return {
            "us_id": payload.us_id,
            "specs": spec_result,
            "speckit": {"version": sk.version},
        }
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.post("/generate-specs-from-output")
async def generate_specs_from_output(payload: SpecFromOutputRequest):
    root = _project_root()
    sk = SpecKitService.ensure_installed_once()
    if not sk.available:
        raise HTTPException(status_code=500, detail=sk.error)

    requirement_prompt = payload.requirement_prompt.strip()
    if not requirement_prompt:
        raise HTTPException(status_code=400, detail="requirement_prompt is required")

    try:
        story = _story_from_output(payload)
        scan = scanner.scan(root)
        ac_prompt = _acceptance_criteria_prompt(story) or requirement_prompt

        speckit_commands = [
            {
                "command": SPECKIT_COMMAND_ORDER[0],
                "prompt": CONSTITUTION_PROMPT.strip(),
            },
            {
                "command": SPECKIT_COMMAND_ORDER[1],
                "prompt": requirement_prompt,
            },
            {
                "command": SPECKIT_COMMAND_ORDER[2],
                "prompt": ac_prompt,
            },
            {
                "command": SPECKIT_COMMAND_ORDER[3],
                "prompt": ac_prompt,
            },
            {
                "command": SPECKIT_COMMAND_ORDER[4],
                "prompt": requirement_prompt,
            },
        ]
        command_trace = SpecKitService.run_prompt_commands(speckit_commands, work_item_id=story.us_id)

        failed_steps = [item for item in command_trace if item.get("status") != "success"]
        if failed_steps:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "SpecKit command execution failed. Markdown generation stopped.",
                    "failed_steps": failed_steps,
                },
            )

        generated_feature_dir = next((item.get("feature_dir") for item in command_trace if item.get("feature_dir")), None)
        if not generated_feature_dir:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "SpecKit ran but no feature directory was returned.",
                    "command_trace": command_trace,
                },
            )

        specs_dir = Path(generated_feature_dir)
        markdown_service.write_feature_plan_and_tasks(
            specs_dir,
            story,
            scan,
            ac_prompt,
        )

        missing_files = _assert_expected_markdown_files(specs_dir, EXPECTED_MARKDOWN_FILES)
        if missing_files:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "SpecKit ran but required markdown files were not generated.",
                    "missing_files": missing_files,
                    "expected_markdown_files": EXPECTED_MARKDOWN_FILES,
                    "specs_dir": str(specs_dir),
                },
            )

        return {
            "success": True,
            "message": "Specification markdown files generated successfully",
            "us_id": story.us_id,
            "specs": {
                "specs_dir": str(specs_dir),
                "requested_files": EXPECTED_MARKDOWN_FILES,
                "scan_summary": {
                    "file_count": len(scan.file_paths),
                    "components": len(scan.components),
                    "routes": len(scan.routes),
                },
            },
            "speckit": {"version": sk.version},
            "requirement_prompt": requirement_prompt,
            "ac_prompt": ac_prompt,
            "constitution_prompt": CONSTITUTION_PROMPT.strip(),
            "speckit_command_order": SPECKIT_COMMAND_ORDER,
            "expected_markdown_files": EXPECTED_MARKDOWN_FILES,
            "final_verification_commands": FINAL_VERIFICATION_COMMANDS,
            "command_trace": command_trace,
        }
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.post("/generate-code")
async def generate_code(payload: StoryRequest):
    root = _project_root()

    try:
        scan = scanner.scan(root)
        specs_dir = _specs_dir(root, payload.us_id)
        if not (specs_dir / "plan.md").exists() or not (specs_dir / "spec.md").exists():
            raise HTTPException(status_code=400, detail="spec.md and plan.md must exist. Run /generate-specs first.")
        code_result = codegen_service.generate_code(root, payload.us_id, scan)
        build_errors = build_service.verify_typescript(root)
        return {
            "us_id": payload.us_id,
            "code": code_result,
            "typescript_errors": build_errors,
        }
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.post("/generate-code-from-output")
async def generate_code_from_output(payload: SpecFromOutputRequest):
    root = _project_root()
    sk = SpecKitService.ensure_installed_once()
    if not sk.available:
        raise HTTPException(status_code=500, detail=sk.error)

    try:
        story = _story_from_output(payload)
        feature_specs_dir = _find_feature_specs_dir(root, story.us_id)
        implement_prompt = _build_implement_prompt_from_markdown(feature_specs_dir)

        implement_trace = SpecKitService.run_implement_with_prompt(feature_specs_dir, implement_prompt)
        if implement_trace.get("status") != "success":
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "speckit/implement command failed.",
                    "failed_step": implement_trace,
                },
            )

        _mirror_feature_specs_as_usid_folder(root, story.us_id, feature_specs_dir)

        scan = scanner.scan(root)
        code_result = codegen_service.generate_code(root, story.us_id, scan)
        build_errors = build_service.verify_typescript(root)

        return {
            "success": True,
            "message": "Code generation completed using speckit/implement and markdown-derived prompt.",
            "us_id": story.us_id,
            "specs_dir": str(feature_specs_dir),
            "implement_prompt": implement_prompt,
            "command_trace": [implement_trace],
            "code": code_result,
            "typescript_errors": build_errors,
        }
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.post("/create-spec")
async def create_spec(payload: StoryRequest):
    root = _project_root()
    sk = SpecKitService.ensure_installed_once()
    if not sk.available:
        raise HTTPException(status_code=500, detail=sk.error)

    try:
        story = await story_service.fetch_and_parse(payload.project_name, payload.us_id)
        scan = scanner.scan(root)
        specs_result = markdown_service.generate_specs(root, story, scan)
        code_result = codegen_service.generate_code(root, payload.us_id, scan)
        build_errors = build_service.verify_typescript(root)

        return {
            "us_id": payload.us_id,
            "story": story.model_dump(),
            "scan_summary": {
                "file_count": len(scan.file_paths),
                "components": len(scan.components),
                "routes": len(scan.routes),
            },
            "specs": specs_result,
            "code": code_result,
            "typescript_errors": build_errors,
            "speckit": {"version": sk.version},
        }
    except Exception as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex


@app.get("/specs/{us_id}")
async def get_specs(us_id: str):
    root = _project_root()
    folder = _specs_dir(root, us_id)
    if not folder.exists():
        raise HTTPException(status_code=404, detail="Specs folder not found")

    result = {}
    for file in folder.rglob("*.md"):
        rel = str(file.relative_to(folder)).replace("\\", "/")
        result[rel] = file.read_text(encoding="utf-8", errors="ignore")
    return {"us_id": us_id, "files": result}


@app.get("/project-tree")
async def project_tree():
    root = _project_root()
    return {"project_root": str(root), "files": scanner.tree(root)}


@app.post("/verify-build")
async def verify_build():
    root = _project_root()
    return build_service.verify_typescript(root)


@app.post("/rollback/{us_id}")
async def rollback(us_id: str):
    root = _project_root()
    restored = rollback_service.rollback(root, us_id)
    return {"us_id": us_id, "restored_files": restored}


@app.get("/speckit/status")
async def speckit_status():
    """Check whether SpecKit (specify CLI) is installed and working."""
    import subprocess, sys
    try:
        result = subprocess.run(
            ["specify", "version"],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
        )
        output = (result.stdout or result.stderr or "").strip()
        if result.returncode == 0 and output:
            return {"installed": True, "version": output}
        raise RuntimeError(output or "non-zero exit")
    except Exception:
        pass
    # fallback via uvx
    try:
        result = subprocess.run(
            ["uvx", "--from", "git+https://github.com/github/spec-kit.git", "specify", "version"],
            capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace",
        )
        output = (result.stdout or result.stderr or "").strip()
        if result.returncode == 0 and output:
            return {"installed": True, "version": output}
    except Exception:
        pass
    return {"installed": False, "version": None}


@app.post("/speckit/install")
async def speckit_install():
    """Uninstall any broken specify package and install specify-cli cleanly."""
    import subprocess, sys
    log: list[str] = []
    # uninstall old
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", "specify", "specify-cli", "speckit", "-y"],
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
        )
        log.append((r.stdout or r.stderr or "").strip())
    except Exception as ex:
        log.append(f"uninstall warning: {ex}")
    # install fresh
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", "install", "specify-cli"],
            capture_output=True, text=True, timeout=120,
            encoding="utf-8", errors="replace",
        )
        log.append((r.stdout or r.stderr or "").strip())
        if r.returncode != 0:
            raise HTTPException(status_code=500, detail={"message": "pip install failed", "log": "\n".join(log)})
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(status_code=500, detail={"message": str(ex), "log": "\n".join(log)}) from ex
    # verify
    try:
        r = subprocess.run(
            ["specify", "version"],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
        )
        version = (r.stdout or r.stderr or "").strip()
        return {"success": True, "version": version, "log": "\n".join(log)}
    except Exception as ex:
        return {"success": True, "version": "installed (verify manually)", "log": "\n".join(log)}
