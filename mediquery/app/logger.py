import logging
import os
from logging.handlers import RotatingFileHandler


def get_logger() -> logging.Logger:
    logger = logging.getLogger("mediquery")
    if logger.handlers:
        return logger

    log_level = logging.INFO if os.getenv("NODE_ENV") == "production" else logging.DEBUG
    logger.setLevel(log_level)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s]: %(message)s")

    # Console
    ch = logging.StreamHandler()
    ch.setLevel(log_level)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # File: combined + error
    os.makedirs("/app/logs", exist_ok=True)
    combined_path = "/app/logs/combined.log"
    error_path = "/app/logs/error.log"

    fh_combined = RotatingFileHandler(combined_path, maxBytes=5_000_000, backupCount=2)
    fh_combined.setLevel(logging.DEBUG)
    fh_combined.setFormatter(fmt)
    logger.addHandler(fh_combined)

    fh_error = RotatingFileHandler(error_path, maxBytes=2_000_000, backupCount=2)
    fh_error.setLevel(logging.ERROR)
    fh_error.setFormatter(fmt)
    logger.addHandler(fh_error)

    return logger

