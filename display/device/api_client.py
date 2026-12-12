import logging
import requests

from config import API_BASE as _BASE

logger = logging.getLogger(__name__)


def get_info() -> dict | None:
    try:
        resp = requests.get(f"{_BASE}/device-info", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch device info: {e}")
        return None


def get_log_level() -> str:
    try:
        resp = requests.get(f"{_BASE}/system/log-level", timeout=3)
        resp.raise_for_status()
        return resp.json().get("log_level", "INFO")
    except requests.RequestException:
        return "INFO"
