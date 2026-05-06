from __future__ import annotations

import logging
from pathlib import Path

from azure_devops_client import AzureDevOpsClient, AzureDevOpsClientError
from config_loader import ConfigError, load_config
from read_ac_agent import ReadACAgent


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def main() -> int:
    setup_logging()
    logger = logging.getLogger("ReadACMain")

    project_root = Path(__file__).resolve().parent.parent
    config_path = project_root / "config.ini"

    logger.info("Loading configuration from %s", config_path)
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        return 1

    client = AzureDevOpsClient(
        organization_url=config["organization_url"],
        project_name=config["project_name"],
        pat_token=config["pat_token"],
        api_version=config["api_version"],
        timeout=config["timeout"],
    )
    agent = ReadACAgent(client)

    try:
        result = agent.read_acceptance_criteria(config["work_item_id"])
    except AzureDevOpsClientError as exc:
        logger.error("Azure DevOps error: %s", exc)
        return 2
    except Exception as exc:  # Defensive catch for unexpected failures.
        logger.exception("Unexpected error: %s", exc)
        return 3

    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
