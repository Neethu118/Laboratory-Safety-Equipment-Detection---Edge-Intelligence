"""Start the server: python run_server.py   (settings are in server/settings.py)"""
import logging
import sys
from logging.handlers import RotatingFileHandler

import uvicorn

from server import settings

LOG_FILE = settings.DATA_DIR / "logs" / "server.log"
CONSOLE_LEVEL = logging.INFO
FILE_LEVEL = logging.DEBUG
LOG_MAX_BYTES = 5_000_000
LOG_BACKUPS = 5


def setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(CONSOLE_LEVEL)
    console.setFormatter(fmt)
    file = RotatingFileHandler(LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")
    file.setLevel(FILE_LEVEL)
    file.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers[:] = [console, file]
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


if __name__ == "__main__":
    setup_logging()
    # log_config=None: uvicorn's own messages go through the handlers above
    uvicorn.run("server.main:app", host=settings.HOST, port=settings.PORT, log_config=None, access_log=False)
