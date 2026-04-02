import logging
import logging.handlers
import os
from datetime import datetime


def setup_logger():
    """Configure logging for the application"""

    # Create logs directory if it doesn't exist
    os.makedirs("logs", exist_ok=True)

    log_filename = f"logs/ascent_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    # Create logger
    logger = logging.getLogger("ascent")
    logger.setLevel(logging.DEBUG)

    # File handler (rotating)
    file_handler = logging.handlers.RotatingFileHandler(
        log_filename,
        maxBytes=5_000_000,  # 5MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    # Formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# Global logger instance
logger = setup_logger()
