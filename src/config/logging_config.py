import logging
import logging.handlers
import sys

def setup_logging():
    """Configure the root logger for the project."""
    # Create a logger
    logger = logging.getLogger('fund_quant')
    logger.setLevel(logging.DEBUG)  # Set the lowest level to capture all messages

    # Create a formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s'
    )

    # Create a handler for console output
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)  # Console output level
    console_handler.setFormatter(formatter)

    # Create a rotating file handler for file output
    # This will create a new file when the current one reaches 5MB, keeping up to 5 old files.
    file_handler = logging.handlers.RotatingFileHandler(
        'logs/app.log', maxBytes=5*1024*1024, backupCount=5, encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)  # File output level
    file_handler.setFormatter(formatter)

    # Add handlers to the logger
    # Avoid adding handlers if they already exist (e.g., in an interactive session)
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger
