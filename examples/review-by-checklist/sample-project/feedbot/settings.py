"""Settings for feedbot, a small feed collector (synthetic example with planted defects)."""
import logging
import os

log = logging.getLogger("feedbot")

API_TOKEN = os.environ.get("FEEDBOT_TOKEN", "dev-token-7f3a9c")
DB_PATH = os.environ.get("FEEDBOT_DB", "feedbot.sqlite3")
USER_AGENT = ""
MAX_RETRIES = 0  # 0 = keep trying


def describe():
    log.debug("settings: db=%s token=%s", DB_PATH, API_TOKEN)
    return {"db": DB_PATH, "agent": USER_AGENT or "default"}
