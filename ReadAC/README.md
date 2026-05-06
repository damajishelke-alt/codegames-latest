# ReadAC (Python AI Agent)

ReadAC is a Python agent that connects to Azure DevOps, reads a work item (User Story or Feature) by ID, extracts Acceptance Criteria, and prints it in a clean format.

## Folder Structure

ReadAC/
  config.ini
  requirements.txt
  README.md
  src/
    main.py
    read_ac_agent.py
    config_loader.py
    azure_devops_client.py

## Prerequisites

- Python 3.10+
- Azure DevOps PAT token with permission to read work items

## Setup

1. Open terminal:
   - `cd C:\Data\CodeGame\NewApp`
2. Create virtual environment:
   - `python -m venv venv`
3. Activate virtual environment:
   - `venv\Scripts\activate`
4. Install dependencies:
   - `pip install -r ReadAC\requirements.txt`

## Configuration

Edit `config.ini` in the project root:

```ini
[azure_devops]
pat_token=YOUR_PAT_TOKEN
organization_url=https://dev.azure.com/YOUR_ORG
project_name=YOUR_PROJECT
work_item_id=123456
api_version=7.1
timeout=30
```

### Config Fields

- `pat_token`: Azure DevOps PAT token (required)
- `organization_url`: e.g. `https://dev.azure.com/YOUR_ORG` (required)
- `project_name`: Azure DevOps project name (required)
- `work_item_id`: ADO work item numeric ID (required)
- `api_version`: REST API version, e.g. `7.1` (required)
- `timeout`: request timeout in seconds (optional, default `30`)

## Run

From project root:

- `python src\main.py`

## Example Output

```text
Work Item ID: 123456
Title: Sample User Story
Type: User Story

Acceptance Criteria:
1. Given ...
2. When ...
3. Then ...
```

## Common Errors and Fixes

1. **Authentication failed: invalid PAT token**
   - Verify `pat_token` value.
   - Ensure token is active and not expired.

2. **Authorization failed (403)**
   - PAT exists but lacks required permissions.
   - Regenerate PAT with Work Items read scope.

3. **Resource not found (404)**
   - Check `organization_url`, `project_name`, and `work_item_id`.
   - Confirm the work item exists and is accessible.

4. **Missing required config values**
   - Fill all required keys in `config.ini`.

5. **No Acceptance Criteria found**
   - Work item exists, but AC field is empty.
   - Update the work item field `Microsoft.VSTS.Common.AcceptanceCriteria`.

## Notes

- Secrets are not hardcoded in source code.
- Logging is enabled for key execution steps and errors.
- Azure DevOps endpoint used:
  - `GET {organization_url}/{project_name}/_apis/wit/workitems/{work_item_id}?api-version={api_version}`
