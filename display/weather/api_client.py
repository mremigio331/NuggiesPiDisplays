import logging
import requests

from config import API_BASE as _BASE

logger = logging.getLogger(__name__)


def _req_id(resp: requests.Response) -> str:
    return resp.headers.get("X-Request-ID", "-")


def get_weather() -> dict | None:
    logger.debug("Fetching weather data")
    try:
        resp = requests.get(f"{_BASE}/weather/data", timeout=15)
        resp.raise_for_status()
        logger.debug(f"Weather data ok req_id={_req_id(resp)}")
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch weather data: {e}")
        return None


def get_settings() -> dict | None:
    logger.debug("Fetching weather settings")
    try:
        resp = requests.get(f"{_BASE}/weather/settings", timeout=5)
        resp.raise_for_status()
        logger.debug(f"Weather settings ok req_id={_req_id(resp)}")
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch weather settings: {e}")
        return None


def get_clock_settings() -> dict | None:
    """The clock's settings. Weather shows the clock's default timezone."""
    try:
        resp = requests.get(f"{_BASE}/clock/settings", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch clock settings: {e}")
        return None


def get_log_level() -> str:
    try:
        resp = requests.get(f"{_BASE}/system/log-level", timeout=3)
        resp.raise_for_status()
        return resp.json().get("log_level", "INFO")
    except requests.RequestException:
        return "INFO"


def clear_force_view() -> None:
    """Mark a "show now" request as consumed."""
    try:
        requests.put(f"{_BASE}/weather/settings", json={"force_view": ""}, timeout=5)
    except requests.RequestException as e:
        logger.error(f"Failed to clear force_view: {e}")
