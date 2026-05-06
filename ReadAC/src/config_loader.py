import configparser
from pathlib import Path
from typing import Any, Dict


class ConfigError(Exception):
    """Raised when configuration is invalid or missing required values."""


def _to_int(value: str, field_name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Invalid integer value for '{field_name}': {value}") from exc


def load_config(config_path: str | Path) -> Dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")

    if "azure_devops" not in parser:
        raise ConfigError("Missing [azure_devops] section in config file.")

    ado = parser["azure_devops"]

    required = ["pat_token", "organization_url", "project_name", "work_item_id", "api_version"]
    missing = [key for key in required if not ado.get(key, "").strip()]
    if missing:
        raise ConfigError(f"Missing required config value(s): {', '.join(missing)}")

    work_item_id = _to_int(ado.get("work_item_id", ""), "work_item_id")

    timeout_raw = ado.get("timeout", "30").strip() or "30"
    timeout = _to_int(timeout_raw, "timeout")
    if timeout <= 0:
        raise ConfigError("timeout must be greater than 0")

    return {
        "pat_token": ado["pat_token"].strip(),
        "organization_url": ado["organization_url"].strip().rstrip("/"),
        "project_name": ado["project_name"].strip(),
        "work_item_id": work_item_id,
        "api_version": ado["api_version"].strip(),
        "timeout": timeout,
    }
