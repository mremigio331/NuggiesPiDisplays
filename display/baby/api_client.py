import logging
import requests

from config import API_BASE as _BASE

logger = logging.getLogger(__name__)


def get_log() -> dict | None:
    try:
        resp = requests.get(f"{_BASE}/baby/log", params={"limit": 1}, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch baby log: {e}")
        return None


def get_log_level() -> str:
    try:
        resp = requests.get(f"{_BASE}/system/log-level", timeout=3)
        resp.raise_for_status()
        return resp.json().get("log_level", "INFO")
    except requests.RequestException:
        return "INFO"


def get_use_24h() -> bool:
    """The Clock's 12h/24h choice, so the Baby times match it."""
    try:
        resp = requests.get(f"{_BASE}/clock/settings", timeout=3)
        resp.raise_for_status()
        return bool(resp.json().get("use_24h", False))
    except requests.RequestException:
        return False
