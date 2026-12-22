import logging
import sys

from app.core.config import settings


def configure_logging() -> None:
    """Configure structured operational logging without exposing secrets or document bodies."""
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stdout,
    )
