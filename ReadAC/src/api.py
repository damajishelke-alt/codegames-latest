"""Flask API server for the ReadAC agent."""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

from azure_devops_client import AzureDevOpsClient, AzureDevOpsClientError
from config_loader import ConfigError, load_config
from read_ac_agent import ReadACAgent


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


app = Flask(__name__)
CORS(app)

setup_logging()
logger = logging.getLogger("ReadACAPI")

# Load configuration
project_root = Path(__file__).resolve().parent.parent
config_path = project_root / "config.ini"

try:
    config = load_config(config_path)
    client = AzureDevOpsClient(
        organization_url=config["organization_url"],
        project_name=config["project_name"],
        pat_token=config["pat_token"],
        api_version=config["api_version"],
        timeout=config["timeout"],
    )
    agent = ReadACAgent(client)
except ConfigError as exc:
    logger.error("Configuration error: %s", exc)
    client = None
    agent = None


@app.route("/api/read-ac", methods=["POST"])
def read_ac():
    """Endpoint to read acceptance criteria for a work item."""
    try:
        if not agent or not client:
            return jsonify({"error": "Agent not initialized. Check configuration."}), 500

        data = request.get_json()
        if not data or "work_item_id" not in data:
            return jsonify({"error": "Missing 'work_item_id' in request body"}), 400

        try:
            work_item_id = int(data["work_item_id"])
        except (ValueError, TypeError):
            return jsonify({"error": "'work_item_id' must be a valid integer"}), 400

        result = agent.read_acceptance_criteria(work_item_id)
        return jsonify({"success": True, "data": result}), 200

    except AzureDevOpsClientError as exc:
        logger.error("Azure DevOps error: %s", exc)
        return jsonify({"error": f"Azure DevOps error: {str(exc)}"}), 500
    except Exception as exc:
        logger.exception("Unexpected error: %s", exc)
        return jsonify({"error": f"Unexpected error: {str(exc)}"}), 500


@app.route("/api/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000, host="127.0.0.1")
