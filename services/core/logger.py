import logging
import os
from typing import Optional


def get_logger(name: str, *, level: Optional[int] = None) -> logging.Logger:
    """Centralized logger.

    Keeps streamlit/webrtc/process logs consistent and avoids duplicate handlers.
    """
    logger = logging.getLogger(name)

    if not logger.handlers:
        logger.setLevel(level or logging.INFO)

        # Stream handler (works in streamlit)
        sh = logging.StreamHandler()
        sh.setLevel(level or logging.INFO)

        fmt = logging.Formatter(
            fmt="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        sh.setFormatter(fmt)
        logger.addHandler(sh)

        # Optional file logger
        log_file = os.environ.get("GYM_COACH_LOG_FILE")
        if log_file:
            try:
                fh = logging.FileHandler(log_file, encoding="utf-8")
                fh.setLevel(level or logging.INFO)
                fh.setFormatter(fmt)
                logger.addHandler(fh)
            except Exception:
                # Never fail app due to logging file misconfiguration.
                pass

    return logger

