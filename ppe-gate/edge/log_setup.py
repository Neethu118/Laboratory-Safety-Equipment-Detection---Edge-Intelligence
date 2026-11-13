"""Logging for the edge device: console (INFO) plus a rotating file (DEBUG) in edge/logs/."""
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
LOG_FILE = "edge.log"
CONSOLE_LEVEL = logging.INFO
FILE_LEVEL = logging.DEBUG
MAX_BYTES = 5_000_000
BACKUPS = 3


def setup():
    os.makedirs(LOG_DIR, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s")
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(CONSOLE_LEVEL)
    console.setFormatter(fmt)
    file = RotatingFileHandler(os.path.join(LOG_DIR, LOG_FILE), maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    file.setLevel(FILE_LEVEL)
    file.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers[:] = [console, file]
    logging.getLogger("ultralytics").setLevel(logging.WARNING)

    log = logging.getLogger("crash")

    def on_crash(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            log.critical("uncaught exception", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    def on_thread_crash(args):
        log.critical("uncaught exception in thread %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = on_crash
    threading.excepthook = on_thread_crash
