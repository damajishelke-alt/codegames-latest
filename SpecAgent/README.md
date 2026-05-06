# SpecAgent

SpecAgent is a flexible AI agent service that uses Azure DevOps Acceptance Criteria as the source of truth for spec and code generation.

## Core Principle

- Acceptance Criteria drives behavior.
- No hardcoded feature names.
- No hardcoded file names, routes, component names, or tech-stack assumptions.
- Existing project structure is scanned before planning.

## Tech

- Python 3.11+
- FastAPI
- Uvicorn
- HTTPX
- BeautifulSoup4
- Python-dotenv
- Pydantic
- OpenAI SDK (optional, configurable)
- Node.js + npm
- Spec Kit (`@github/speckit`)

## Environment Variables

Create a `.env` file from `.env.example`.

| Variable | Required | Description |
|----------|----------|-------------|
| GITHUB_TOKEN | No | Reserved for integrations |
| AZURE_DEVOPS_PAT | Yes | Azure DevOps PAT for work item fetch |
| ADO_ORG_URL | Yes | Azure DevOps org URL (example: `https://dev.azure.com/my-org`) |
| CODEGEN_PROJECT_ROOT | Yes | Target app root to scan and update (default: `CodeGameUI`) |
| OPENAI_API_KEY | No | Required only for LLM-based code edits |
| OPENAI_MODEL | No | OpenAI model name (default: `gpt-4o-mini`) |

## Installation

1. Install Python dependencies:

	 `pip install -r requirements.txt`

2. Ensure Node.js and npm are installed.

3. SpecAgent checks Spec Kit at startup:

	 - `npx @github/speckit --version`
	 - If missing: `npm install -g @github/speckit`

## Run

`python run.py`

Server default: `http://localhost:8000`

## Request Body

```json
{
	"us_id": "123456",
	"project_name": "MyADOProject"
}
```

## Endpoints

- `POST /create-spec`
	- Full pipeline: parse AC, scan project, generate markdown, generate code, validate targets, run TS build check.

- `POST /parse-ac`
	- Fetch and parse Acceptance Criteria only.

- `POST /generate-specs`
	- Generate markdown files only.

- `POST /generate-code`
	- Generate code from existing markdown files.

- `GET /specs/{us_id}`
	- Return markdown files under `specs/<US-ID>/`.

- `GET /project-tree`
	- Return current project file tree.

- `POST /verify-build`
	- Run `npx tsc --noEmit` and return parsed errors.

- `POST /rollback/{us_id}`
	- Restore backed-up `.bak` files.

## Endpoint Examples

Example body:

```json
{
	"us_id": "123456",
	"project_name": "MyADOProject"
}
```

PowerShell examples:

- Parse AC
	- `Invoke-RestMethod -Method Post -Uri http://localhost:8000/parse-ac -ContentType 'application/json' -Body '{"us_id":"123456","project_name":"MyADOProject"}'`
- Generate specs only
	- `Invoke-RestMethod -Method Post -Uri http://localhost:8000/generate-specs -ContentType 'application/json' -Body '{"us_id":"123456","project_name":"MyADOProject"}'`
- Generate code from existing specs
	- `Invoke-RestMethod -Method Post -Uri http://localhost:8000/generate-code -ContentType 'application/json' -Body '{"us_id":"123456","project_name":"MyADOProject"}'`
- Full pipeline
	- `Invoke-RestMethod -Method Post -Uri http://localhost:8000/create-spec -ContentType 'application/json' -Body '{"us_id":"123456","project_name":"MyADOProject"}'`

## Acceptance Criteria Parsing Rules

Source field:

- `Microsoft.VSTS.Common.AcceptanceCriteria`

Decoding/parsing:

1. Decode all HTML entities (`&nbsp;`, `&quot;`, `&bull;`, and all others).
2. Parse by priority:
	 - `<li>`
	 - bullet lines (`•`, `●`, `-`, `*`)
	 - numbered lines (`1.`, `2.`, ...)
	 - line-by-line fallback
3. Return structured numbered AC items (never as one large block).

## Specs Output

Generated path:

- `specs/<US-ID>/`

Generated files:

- `constitution.md`
- `spec.md`
- `plan.md`
- `tasks.md`
- `checklist.md`
- `clarification.md` (when needed)
- conditional files:
	- `api-contracts.md`
	- `data-model.md`
	- `test-scenarios.md`
	- `ux-flows.md`

## Smart Markdown Updates

- If `spec.md` exists: replace only `## Acceptance Criteria`.
- If `plan.md` exists: update only `## Implementation Targets`.
- If `tasks.md` or `checklist.md` exists: append timestamped update block.
- Other existing markdown files: append `## Updated <timestamp>` block.
- Never truncate unrelated sections.

## Code Generation Rules

- Reads `plan.md` `## Implementation Targets` table as source of truth.
- `MODIFY` target:
	- file must exist
	- create backup first: `specs/<US-ID>/backup/<relative-path>.bak`
	- modify in place
- `CREATE` target:
	- file must not exist
	- create only planned files

Validation:

- Reject unexpected generated files.
- Warn for planned CREATE files not generated.

## Build Validation

Runs:

- `npx tsc --noEmit`

Error output format:

```json
[
	{
		"file": "src/App.tsx",
		"line": 10,
		"error_code": "TS2322",
		"message": "..."
	}
]
```

## Troubleshooting

- **Spec Kit unavailable**
	- Install manually: `npm install -g @github/speckit`
	- Verify: `npx @github/speckit --version`

- **Azure DevOps fetch fails**
	- Confirm `AZURE_DEVOPS_PAT`, `ADO_ORG_URL`, project name, and `us_id`.

- **Target project not found**
	- Confirm `CODEGEN_PROJECT_ROOT` points to existing app root.

- **No TypeScript output parsed**
	- Ensure `typescript` is configured in the target project and `tsconfig.json` exists.
