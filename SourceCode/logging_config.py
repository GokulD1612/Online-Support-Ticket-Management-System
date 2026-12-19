import logging
from pathlib import Path


def configure_logging() -> logging.Logger:
    log_path = Path(__file__).parent.parent / "logs" / "application.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("support_tickets")
    logger.setLevel(logging.INFO)
    if not any(getattr(handler, "baseFilename", None) == str(log_path) for handler in logger.handlers):
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger