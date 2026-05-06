from __future__ import annotations

import logging
from typing import Any, Dict

import requests
from requests.auth import HTTPBasicAuth
from requests.exceptions import RequestException


class AzureDevOpsClientError(Exception):
    """Raised when Azure DevOps API interaction fails."""


class AzureDevOpsClient:
    def __init__(
        self,
        organization_url: str,
        project_name: str,
        pat_token: str,
        api_version: str,
        timeout: int = 30,
    ) -> None:
        self.organization_url = organization_url.rstrip("/")
        self.project_name = project_name
        self.api_version = api_version
        self.timeout = timeout
        self.auth = HTTPBasicAuth("", pat_token)
        self.logger = logging.getLogger(self.__class__.__name__)

    def _build_work_item_url(self, work_item_id: int) -> str:
        return (
            f"{self.organization_url}/{self.project_name}/_apis/wit/workitems/"
            f"{work_item_id}?api-version={self.api_version}"
        )

    def fetch_work_item(self, work_item_id: int) -> Dict[str, Any]:
        url = self._build_work_item_url(work_item_id)
        self.logger.info("Fetching work item %s from Azure DevOps", work_item_id)

        try:
            response = requests.get(url, auth=self.auth, timeout=self.timeout)
        except RequestException as exc:
            raise AzureDevOpsClientError(f"Network/API request failed: {exc}") from exc

        if response.status_code == 401:
            raise AzureDevOpsClientError("Authentication failed: invalid PAT token.")
        if response.status_code == 403:
            raise AzureDevOpsClientError("Authorization failed: PAT does not have required permissions.")
        if response.status_code == 404:
            raise AzureDevOpsClientError(
                "Resource not found: check organization URL, project name, and work item ID."
            )

        if not response.ok:
            raise AzureDevOpsClientError(
                f"Azure DevOps API error ({response.status_code}): {response.text}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise AzureDevOpsClientError("Invalid JSON response from Azure DevOps API.") from exc
