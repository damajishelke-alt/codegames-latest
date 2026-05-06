from __future__ import annotations

import html
import logging
import re
from typing import Any, Dict

from azure_devops_client import AzureDevOpsClient, AzureDevOpsClientError


class ReadACAgent:
    SUPPORTED_TYPES = {"User Story", "Feature"}
    AC_FIELD = "Microsoft.VSTS.Common.AcceptanceCriteria"

    def __init__(self, client: AzureDevOpsClient) -> None:
        self.client = client
        self.logger = logging.getLogger(self.__class__.__name__)

    @staticmethod
    def _html_to_text(value: str) -> str:
        # Acceptance Criteria may be returned as HTML.
        text = re.sub(r"<br\s*/?>", "\n", value, flags=re.IGNORECASE)
        text = re.sub(r"</p>\s*<p>", "\n\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", "", text)
        text = html.unescape(text)

        # Clean excessive blank lines and surrounding spaces.
        lines = [line.rstrip() for line in text.splitlines()]
        cleaned = "\n".join(lines).strip()
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned

    def read_acceptance_criteria(self, work_item_id: int) -> str:
        self.logger.info("ReadAC agent started for work item %s", work_item_id)

        try:
            work_item = self.client.fetch_work_item(work_item_id)
        except AzureDevOpsClientError:
            self.logger.exception("Failed to fetch work item")
            raise

        fields: Dict[str, Any] = work_item.get("fields", {})
        item_type = fields.get("System.WorkItemType", "Unknown")
        title = fields.get("System.Title", "(No title)")

        if item_type not in self.SUPPORTED_TYPES:
            self.logger.warning(
                "Work item type '%s' is not in supported types %s",
                item_type,
                sorted(self.SUPPORTED_TYPES),
            )

        raw_ac = fields.get(self.AC_FIELD)
        if raw_ac is None or str(raw_ac).strip() == "":
            ac_text = "No Acceptance Criteria found for this work item."
        else:
            ac_text = self._html_to_text(str(raw_ac))

        output = (
            f"Work Item ID: {work_item_id}\n"
            f"Title: {title}\n"
            f"Type: {item_type}\n\n"
            f"Acceptance Criteria:\n"
            f"{ac_text}\n"
        )

        self.logger.info("ReadAC agent completed successfully")
        return output
