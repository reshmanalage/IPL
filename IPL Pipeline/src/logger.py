"""logger.py — rotating console + file logger."""
import logging, sys
from logging.handlers import RotatingFileHandler
from datetime import date
from pathlib import Path

def get_logger(name: str = "ipl_pipeline") -> logging.Logger:
    from src.config import LOGS_DIR, LOG_LEVEL, LOG_MAX_BYTES, LOG_BACKUP_COUNT
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"pipeline_{date.today()}.log"
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S")
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt); ch.setLevel(logging.INFO)
    fh = RotatingFileHandler(log_file, maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT, encoding="utf-8")
    fh.setFormatter(fmt); fh.setLevel(logging.DEBUG)
    logger.addHandler(ch); logger.addHandler(fh)
    logger.propagate = False
    return logger
